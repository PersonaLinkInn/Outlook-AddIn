"""notifications.py -- Webhook + Verarbeitung fuer Microsoft Graph Change
Notifications (server-seitige Auto-Kategorisierung eingehender Mails, EU).

ARCHITEKTUR (vgl. docs/Auto-Kategorisierung-ServerSide-Status.md):
  1. Graph-Subscription (changeType=created, resource inbox/messages) -> Graph
     POSTet Notifications an unseren Webhook.
  2. Webhook (POST /notifications):
       a) Validierungs-Handshake: kommt ``validationToken`` als Query-Parameter,
          echoen wir ihn als text/plain mit HTTP 200 zurueck (Graph-Contract).
       b) clientState-Pruefung: jedes Notification-Value traegt ``clientState``;
          wir vergleichen konstantzeitig mit dem Secret aus dem Key Vault. Nur
          passende Notifications werden verarbeitet. Ungueltige werden verworfen.
       c) SOFORT 202 quittieren (Graph erwartet Antwort < ~3 s); die eigentliche
          Verarbeitung laeuft asynchron (BackgroundTasks / in Functions: Queue).
  3. Verarbeitung (``process_notification``): Nachricht via Graph laden ->
     engine.categorize_mail (EU-Mistral) -> Mapping (engine.mailcategory) ->
     Master-Kategorien idempotent sicherstellen -> categories PATCHen.

INVARIANTEN (hart):
  * KI-Kennzeichnung: gesetzte Kategorien tragen den KI-Praefix (mailcategory).
  * Manuelle Nutzer-Kategorien werden NIE ueberschrieben/entfernt.
  * KEIN Mail-Inhalt wird geloggt oder persistiert (nur categorize).
  * clientState/Secret nur aus Key Vault/Env; Token/clientState NIE geloggt.
  * No-Auto-Send: dieser Pfad versendet nichts; er kategorisiert nur.

TESTBARKEIT: Die Fachfunktionen (``parse_notifications``, ``verify_client_state``,
``build_validation_response``, ``process_notification``) sind rein und nehmen den
GraphClient + die categorize-Funktion als Parameter -> ohne Netz/Token beweisbar
(backend/tests/proof_notifications.py, tests/test_notifications.py).
"""
from __future__ import annotations

import hmac
import logging
import re
from dataclasses import dataclass

from engine.mailcategory import (
    MasterCategoryDef,
    compute_categories_to_add,
    compute_master_categories_to_create,
    map_categorize_to_category,
)

log = logging.getLogger("backend.notifications")

# resource-Formen, die Graph fuer Postfach-Nachrichten liefert, z. B.:
#   "Users/{uid}/Messages/{mid}"  oder
#   "users/{uid}/mailFolders('inbox')/messages/{mid}"
_RESOURCE_RE = re.compile(
    r"[Uu]sers/(?P<uid>[^/]+)/.*?[Mm]essages/(?P<mid>[^/?]+)"
)


# --------------------------------------------------------------------------- #
# Datentraeger (bewusst OHNE Mail-Inhalt)
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class NotificationItem:
    """Eine einzelne Change Notification -- NUR Metadaten, KEIN Mail-Inhalt."""
    change_type: str
    resource: str
    client_state: str
    user_id: str
    message_id: str


@dataclass(frozen=True)
class ProcessResult:
    """Ergebnis der Verarbeitung EINER Notification (fuer Proof/Telemetrie).
    Enthaelt bewusst KEINEN Betreff/Absender/Body."""
    handled: bool
    category_key: str | None = None      # z. B. "ZU_BEANTWORTEN"
    created_master: int = 0              # Anzahl neu angelegter Masterkategorien
    patched: bool = False                # wurde categories geschrieben?
    skipped_reason: str | None = None    # z. B. "already_ki_tagged", "not_created_event"


# --------------------------------------------------------------------------- #
# Handshake + clientState
# --------------------------------------------------------------------------- #
def build_validation_response(query_params: dict) -> str | None:
    """Validierungs-Handshake: liefert den zu echoenden ``validationToken`` zurueck,
    wenn Graph gerade die Subscription verifiziert -- sonst None (echte Notification).
    Der Aufrufer antwortet dann 200 text/plain mit exakt diesem Wert."""
    if not query_params:
        return None
    # Graph nutzt "validationToken"; Groß-/Kleinschreibung defensiv behandeln.
    for k, v in query_params.items():
        if str(k).lower() == "validationtoken":
            return str(v)
    return None


def verify_client_state(received: str | None, expected: str | None) -> bool:
    """Konstantzeit-Vergleich des clientState. Fail-closed: ist kein erwarteter
    Wert konfiguriert, gilt JEDE Notification als nicht vertrauenswuerdig (False).
    Der clientState wird NIE geloggt."""
    if not expected or received is None:
        return False
    return hmac.compare_digest(str(received), str(expected))


# --------------------------------------------------------------------------- #
# Parsing (nur Metadaten extrahieren)
# --------------------------------------------------------------------------- #
def _parse_resource(resource: str) -> tuple[str, str]:
    """Extrahiert (user_id, message_id) aus dem Graph-resource-Pfad. ('','') wenn
    kein Match (dann wird die Notification spaeter verworfen)."""
    m = _RESOURCE_RE.search(resource or "")
    if not m:
        return "", ""
    return m.group("uid"), m.group("mid")


def parse_notifications(payload: dict) -> list[NotificationItem]:
    """Parst das Graph-Notification-Envelope ({"value": [...]}) in NotificationItems.
    Robust gegen fehlende Felder; extrahiert user_id/message_id aus resource ODER
    resourceData.id. Wirft nie -- ungueltige Eintraege werden ausgelassen."""
    items: list[NotificationItem] = []
    for v in (payload or {}).get("value", []) or []:
        resource = str(v.get("resource", "") or "")
        uid, mid = _parse_resource(resource)
        # resourceData.id ist die zuverlaessigere Message-ID-Quelle, wenn vorhanden.
        rd_id = str((v.get("resourceData") or {}).get("id", "") or "")
        if rd_id:
            mid = rd_id
        if not uid or not mid:
            continue
        items.append(NotificationItem(
            change_type=str(v.get("changeType", "") or ""),
            resource=resource,
            client_state=str(v.get("clientState", "") or ""),
            user_id=uid,
            message_id=mid,
        ))
    return items


def accept_notifications(payload: dict, expected_client_state: str | None
                         ) -> list[NotificationItem]:
    """Parst + filtert: gibt NUR Notifications mit gueltigem clientState und
    changeType 'created' zurueck (die einzigen, die wir kategorisieren). Alle
    anderen werden still verworfen (der Webhook quittiert dennoch 202)."""
    out: list[NotificationItem] = []
    for item in parse_notifications(payload):
        if not verify_client_state(item.client_state, expected_client_state):
            log.warning("Notification mit ungueltigem clientState verworfen.")
            continue
        if item.change_type.lower() != "created":
            continue
        out.append(item)
    return out


# --------------------------------------------------------------------------- #
# Verarbeitung (Graph-Load -> categorize -> Mapping -> Kategorie setzen)
# --------------------------------------------------------------------------- #
def process_notification(item: NotificationItem, graph, categorize_fn, cfg,
                         sprache: str = "de") -> ProcessResult:
    """Kern-Pipeline fuer EINE Notification. Rein orchestrierend; Graph + LLM sind
    injizierte Abhaengigkeiten (Tests reichen Fakes). Schreibt NIE Mail-Inhalt in
    Logs/Speicher.

    Schritte:
      1. Nachricht laden (Betreff/Absender/Body/Kategorien) -- Body transient.
      2. engine.categorize_mail -> Triage-Ergebnis.
      3. map_categorize_to_category -> genau EINE deutsche KI-Kategorie.
      4. fehlende Master-Kategorien idempotent anlegen.
      5. compute_categories_to_add (manuelle/bestehende KI-Kategorien unberuehrt)
         -> falls noetig categories PATCHen (bestehende + neue).
    """
    if item.change_type.lower() != "created":
        return ProcessResult(handled=False, skipped_reason="not_created_event")

    # 1. Nachricht laden -- Body wird NUR an die Triage weitergereicht, nie gespeichert.
    msg = graph.get_message(item.user_id, item.message_id)

    # 2. Triage (EU-Engine). categorize_fn(cfg, von, betreff, body, sprache).
    res = categorize_fn(cfg, msg.get("von", ""), msg.get("betreff", ""),
                        msg.get("body", ""), sprache)

    # 3. Mapping -> deutsche KI-Kategorie.
    desired: MasterCategoryDef = map_categorize_to_category(res)

    # 4. Master-Kategorien idempotent sicherstellen.
    existing_master = graph.get_master_categories(item.user_id)
    missing = compute_master_categories_to_create(existing_master)
    created = 0
    if missing:
        graph.create_master_categories(item.user_id, [
            {"displayName": d.display_name, "color": d.graph_color} for d in missing
        ])
        created = len(missing)

    # 5. Kategorie am Item ergaenzen -- manuelle Kategorien bleiben unangetastet.
    existing_cats = list(msg.get("categories") or [])
    to_add = compute_categories_to_add(existing_cats, desired)
    if not to_add:
        return ProcessResult(handled=True, category_key=desired.key,
                             created_master=created, patched=False,
                             skipped_reason="already_ki_tagged")

    # PATCH mit der VOLLSTAENDIGEN Liste (bestehende + neue) -> nichts geht verloren.
    graph.set_message_categories(item.user_id, item.message_id,
                                 existing_cats + to_add)
    log.info("Auto-Kategorisierung gesetzt: key=%s (neue Masterkat.=%d)",
             desired.key, created)   # kein Betreff/Absender/Body/Token
    return ProcessResult(handled=True, category_key=desired.key,
                         created_master=created, patched=True)


def process_all(items, graph, categorize_fn, cfg, sprache: str = "de"
                ) -> list[ProcessResult]:
    """Verarbeitet mehrere Notifications defensiv: ein Fehler bei einer Nachricht
    stoppt die anderen nicht (Change Notifications werden gebatcht geliefert)."""
    results: list[ProcessResult] = []
    for item in items:
        try:
            results.append(process_notification(item, graph, categorize_fn, cfg, sprache))
        except Exception as e:  # noqa: BLE001 -- nie Inhalt/Token loggen, nur Typ
            log.warning("Verarbeitung einer Notification fehlgeschlagen (%s).",
                        type(e).__name__)
            results.append(ProcessResult(handled=False, skipped_reason="error"))
    return results
