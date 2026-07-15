"""draftprep.py -- L2 "Entwurf liegt bereit": server-seitige Orchestrierung, die
aus einer eingehenden Mail einen Outlook-Antwort-Entwurf am Thread erzeugt.

ARCHITEKTUR (analog backend/notifications.py, vgl. docs/Plan-Konkurrenzreife-
HalloPetra.md Luecke L2):
  1. Nachricht via Graph laden (Body transient, nie speichern).
  2. Triage (engine.categorize) -> ``antwort_noetig``? Wenn nein -> kein Entwurf.
  3. Nutzer-Settings (Stilprofil + Signatur) aus dem settings_store holen
     (keyed per user_id/OID) -- server-seitig gespiegelt vom Add-in.
  4. Entwurf bauen (engine.build_reply_draft): gehaertete Guardrails +
     Signatur server-seitig verbatim angehaengt.
  5. Entwurf via Graph als Draft an den Thread haengen (createReply + PATCH Body).
  6. Original-Mail idempotent mit der Marker-Kategorie "KI - Entwurf bereit"
     markieren (ueberschreibt nichts; manuelle + bestehende KI-Kategorien bleiben).

INVARIANTEN (hart):
  * KEIN Auto-Versand: es entsteht NUR ein Draft. Der Mensch sendet in Outlook
    (No-Auto-Send bleibt gewahrt: Draft != Versand).
  * KI-Kennzeichnung: die Marker-Kategorie traegt den sichtbaren KI-Praefix
    (engine.mailcategory.KI_KATEGORIE_PREFIX, EU AI Act Art. 50).
  * Idempotenz: traegt die Mail schon den Marker ODER haengt am Thread bereits
    ein Entwurf -> uebersprungen (kein Zweit-Entwurf).
  * KEIN Mail-Inhalt/Token wird geloggt oder ins Ergebnis geschrieben (nur Typ/
    Status). ``DraftPrepResult`` traegt bewusst KEINEN Betreff/Absender/Body.

FEATURE-GATE: Diese Logik wird NICHT scharfgeschaltet. Sie ist rein orchestrierend;
Graph + LLM (categorize_fn/draft_fn) sind injizierte Abhaengigkeiten -> ohne Netz/
Token/Live-Graph beweisbar (tests/test_draftprep.py mit FakeGraph + gemocktem llm +
InMemorySettingsStore). Das Scharfschalten (Worker-Verdrahtung) sitzt hinter dem
Default-AUS-Flag ``Settings.draft_preparation_enabled`` (config.py) UND bleibt
zusaetzlich Guard-/Consent-/Deploy-gated (s. Modul-Kopf der Tests).
"""
from __future__ import annotations

import html as _html
import logging
from dataclasses import dataclass

from engine.mailcategory import KI_KATEGORIE_PREFIX

log = logging.getLogger("backend.draftprep")

# Marker-Kategorie am Original: signalisiert "es liegt ein KI-Entwurf bereit".
# Traegt denselben sichtbaren KI-Praefix wie die Triage-Kategorien (KI-Kennzeichnung)
# und ist damit fuer den Nutzer klar als KI-gesetzt erkennbar. BEWUSST NICHT in die
# 9 mailcategory-Master aufgenommen (das ist eine Triage-Liste; der Marker ist ein
# eigenes Zustands-Signal) -> keine Aenderung an der Paritaet zu eventCategorize.ts.
DRAFT_READY_CATEGORY = KI_KATEGORIE_PREFIX + "Entwurf bereit"


@dataclass(frozen=True)
class DraftPrepResult:
    """Ergebnis der Entwurfs-Vorbereitung EINER Mail (fuer Proof/Telemetrie).
    Enthaelt bewusst KEINEN Betreff/Absender/Body/Entwurfstext."""
    handled: bool
    drafted: bool = False                # wurde ein Outlook-Entwurf angelegt?
    patched: bool = False                # wurde die Marker-Kategorie gesetzt?
    category_key: str | None = None      # "DRAFT_READY", wenn markiert
    skipped_reason: str | None = None    # z. B. "already_draft_ready", "no_reply_needed"


def _status_of(exc) -> int | None:
    """HTTP-Status einer Transport-Exception (duck-typed) -- nur der Code, nie
    Body/Header/Token."""
    for attr in ("code", "status_code", "status"):
        v = getattr(exc, attr, None)
        if isinstance(v, int):
            return v
    return None


def to_html_body(text: str) -> str:
    """Wandelt den (plain-text) Entwurf server-seitig in einen HTML-Body fuer den
    Graph-Draft-PATCH. HTML-escaped + Zeilenumbrueche als <br>, in ein <div>
    gewrappt (Outlook behaelt so die Absaetze bei) -- vgl. Plan-Schritt 3
    ("<div>-Wrapper-Learning")."""
    escaped = _html.escape(str(text or ""))
    return "<div>" + escaped.replace("\n", "<br>") + "</div>"


def _marker_to_add(existing_categories, marker: str) -> list[str]:
    """Idempotenz-Helfer fuer die Marker-Kategorie: fuegt ``marker`` nur hinzu,
    wenn er noch nicht am Item haengt. Anders als
    engine.mailcategory.compute_categories_to_add (das bei JEDER vorhandenen
    KI-Kategorie abbricht) ist der Entwurf-Marker ein EIGENES Signal und darf
    zusaetzlich zu einer bestehenden Triage-Kategorie (z. B. "KI - Zu beantworten")
    gesetzt werden. Manuelle + andere KI-Kategorien bleiben unangetastet."""
    names = existing_categories or []
    return [] if marker in names else [marker]


def prepare_reply_draft(item, graph, categorize_fn, draft_fn, cfg, knowledge,
                        settings_store, sprache: str = "de") -> DraftPrepResult:
    """Kern-Pipeline fuer EINE Mail (L2). Rein orchestrierend; Graph, Triage
    (``categorize_fn``) und Entwurfsbau (``draft_fn`` = engine.build_reply_draft)
    sind injizierte Abhaengigkeiten -> ohne Netz/Token/LLM beweisbar. Schreibt NIE
    Mail-Inhalt in Logs/Speicher/Ergebnis.

    ``item`` ist ein NotificationItem (backend.notifications) -- gebraucht werden
    ``change_type``, ``user_id``, ``message_id``.
    """
    if item.change_type.lower() != "created":
        return DraftPrepResult(handled=False, skipped_reason="not_created_event")

    # 1. Nachricht laden -- Body nur transient an die Triage/den Entwurf.
    msg = graph.get_message(item.user_id, item.message_id)
    existing_cats = list(msg.get("categories") or [])

    # 2. Idempotenz A: Original traegt bereits den "Entwurf bereit"-Marker
    #    -> nichts zu tun (spart den LLM-Call), kein Zweit-Entwurf.
    if DRAFT_READY_CATEGORY in existing_cats:
        return DraftPrepResult(handled=True, skipped_reason="already_draft_ready")

    # 3. Idempotenz B: haengt am Thread schon ein Entwurf (unser frueherer ODER
    #    eine vom Nutzer begonnene Antwort)? Dann NICHT ueberschreiben. (Vor der
    #    Triage geprueft -> spart den LLM-Call.)
    conv_id = str(msg.get("conversationId") or "")
    if conv_id and graph.thread_has_ai_draft(item.user_id, conv_id):
        return DraftPrepResult(handled=True, skipped_reason="draft_exists")

    # 4. Triage: ist ueberhaupt eine Antwort noetig? Wenn nein -> kein Entwurf.
    res = categorize_fn(cfg, msg.get("von", ""), msg.get("betreff", ""),
                        msg.get("body", ""), sprache)
    if not res.get("antwort_noetig"):
        return DraftPrepResult(handled=True, skipped_reason="no_reply_needed")

    # 5. Nutzer-Settings (Stilprofil + Signatur) aus dem Store (keyed per OID).
    settings = settings_store.get(item.user_id) or {}
    stil_profil = settings.get("stil_profil", "") or ""
    signatur = settings.get("signatur", "") or ""

    # 6. Entwurf bauen (gehaertete Guardrails + Signatur server-seitig angehaengt).
    built = draft_fn(cfg, knowledge, msg.get("von", ""), msg.get("betreff", ""),
                     msg.get("body", ""), stil_profil=stil_profil,
                     signatur=signatur, sprache=sprache)

    # 7. Entwurf als Draft an den Thread haengen (createReply + Body PATCH).
    #    KEIN Versand -- es entsteht nur ein Draft im Entwuerfe-Ordner.
    draft_id = graph.create_reply_draft(item.user_id, item.message_id)
    graph.update_draft_body(item.user_id, draft_id,
                            to_html_body(built.get("antwort", "")))

    # 8. Original idempotent markieren -- manuelle + bestehende KI-Kategorien
    #    bleiben erhalten (nur der Marker kommt hinzu). If-Match/412 (T9b-Muster).
    patched = False
    to_add = _marker_to_add(existing_cats, DRAFT_READY_CATEGORY)
    if to_add:
        etag = str(msg.get("etag") or "") or None
        try:
            graph.set_message_categories(item.user_id, item.message_id,
                                         existing_cats + to_add, etag=etag)
        except Exception as e:  # noqa: BLE001 -- nur 412 behandeln, Rest weiter
            if _status_of(e) != 412:
                raise
            log.info("Marker-PATCH 412 (parallele Aenderung) -- re-read + retry.")
            fresh = graph.get_message(item.user_id, item.message_id)
            fresh_cats = list(fresh.get("categories") or [])
            to_add = _marker_to_add(fresh_cats, DRAFT_READY_CATEGORY)
            if to_add:
                graph.set_message_categories(
                    item.user_id, item.message_id, fresh_cats + to_add,
                    etag=str(fresh.get("etag") or "") or None)
        patched = True

    log.info("L2-Entwurf angelegt (Marker gesetzt=%s).", patched)  # kein Inhalt/Token
    return DraftPrepResult(handled=True, drafted=True, patched=patched,
                           category_key="DRAFT_READY")
