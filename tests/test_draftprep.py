"""pytest: L2 "Entwurf liegt bereit" -- gate-freier, offline-testbarer Kern.

Deckt engine.build_reply_draft (Draft-Bauen mit Stil + server-seitig angehaengter
Signatur) und backend.draftprep.prepare_reply_draft (Orchestrierung: Triage ->
Settings -> Entwurf -> Graph-Draft -> Marker-Kategorie) ab -- mit FakeGraph,
gemocktem llm_complete und InMemorySettingsStore. KEIN Netz/Token/Live-Graph/LLM.

Beweist u. a.: Draft mit Stil+Signatur; Signatur verbatim im Entwurf/Body;
Idempotenz (kein Zweit-Draft, wenn Marker ODER Thread-Draft existiert);
antwort_noetig=false -> kein Draft; KEIN Mail-Inhalt im Ergebnis.

Alle Daten sind synthetisch (keine echten personenbezogenen Daten).
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import engine.draft as edraft                                    # noqa: E402
from engine.draft import build_reply_draft                       # noqa: E402
from engine.mailcategory import KI_KATEGORIE_PREFIX              # noqa: E402
from backend.draftprep import (DRAFT_READY_CATEGORY,             # noqa: E402
                               prepare_reply_draft, to_html_body)
from backend.notifications import NotificationItem               # noqa: E402
from backend.settings_store import InMemorySettingsStore         # noqa: E402

KB = "SolarMuster GmbH. Tel 0123. Erstanfrage: kostenloser Vor-Ort-Termin."
TRIAGE_CAT = KI_KATEGORIE_PREFIX + "Zu beantworten"

REPLY_JSON = {
    "kategorie": "erstanfrage", "dringlichkeit": "normal", "antwort_noetig": True,
    "zusammenfassung": ["Erstanfrage PV"],
    "varianten": [{"betreff": "Re: Anfrage", "antwort": "Guten Tag,\n\nvielen Dank."}],
}


def _mock_llm(cfg, system, user_msg, max_tokens=1200, timeout=90, **kw):
    return json.dumps(REPLY_JSON)


def _item(uid="U1", mid="M1", change="created"):
    return NotificationItem(change_type=change, resource="Users/U/Messages/M",
                            client_state="", user_id=uid, message_id=mid)


# --------------------------------------------------------------------------- #
# Fakes (kein Netz, kein Token) -- protokollieren die Graph-Aufrufe.
# --------------------------------------------------------------------------- #
class FakeGraph:
    def __init__(self, message, thread_draft=False):
        self._message = message
        self._thread_draft = thread_draft
        self.created_reply_for = None
        self.updated = None            # (draft_id, html_body)
        self.patched = None
        self.patched_etag = None
        self._draft_seq = 0

    def get_message(self, user_id, message_id):
        return dict(self._message)

    def thread_has_ai_draft(self, user_id, conversation_id):
        return self._thread_draft

    def create_reply_draft(self, user_id, message_id):
        self.created_reply_for = message_id
        self._draft_seq += 1
        return f"draft-{self._draft_seq}"

    def update_draft_body(self, user_id, draft_id, html_body):
        self.updated = (draft_id, html_body)

    def set_message_categories(self, user_id, message_id, categories, etag=None):
        self.patched = list(categories)
        self.patched_etag = etag


def categorize_yes(cfg, von, betreff, body, sprache="de"):
    return {"kategorie": "erstanfrage", "antwort_noetig": True, "labels": ["angebot"]}


def categorize_no(cfg, von, betreff, body, sprache="de"):
    return {"kategorie": "spam", "antwort_noetig": False, "labels": ["newsletter"]}


# --------------------------------------------------------------------------- #
# engine.build_reply_draft -- Draft-Bauen mit Stil + Signatur
# --------------------------------------------------------------------------- #
def test_build_reply_draft_appends_signature_and_uses_style(monkeypatch):
    seen = {}

    def rec(cfg, system, user_msg, max_tokens=1200, timeout=90, **kw):
        seen["system"] = system
        return json.dumps(REPLY_JSON)

    monkeypatch.setattr(edraft, "llm_complete", rec)
    out = build_reply_draft({}, KB, "k@x.de", "Anfrage", "Wir wollen Solar.",
                            stil_profil="Locker, Du-Form.",
                            signatur="Viele Gruesse\nMax\nSolar GmbH")
    assert out["betreff"] == "Re: Anfrage"
    assert out["ki_generiert"] is True
    # Signatur server-seitig verbatim ANGEHAENGT (nicht von der KI erzeugt).
    assert out["antwort"].endswith("Viele Gruesse\nMax\nSolar GmbH")
    assert out["antwort"].startswith("Guten Tag,")
    # Stilprofil ging in den Prompt; signatur_vorhanden unterdrueckt eigenen Abschluss.
    assert "STILPROFIL" in seen["system"]
    assert "SIGNATUR (VERBINDLICH)" in seen["system"]


def test_build_reply_draft_without_signature_no_append(monkeypatch):
    monkeypatch.setattr(edraft, "llm_complete", _mock_llm)
    out = build_reply_draft({}, KB, "k@x.de", "Anfrage", "Body")
    assert out["antwort"] == "Guten Tag,\n\nvielen Dank."   # unveraendert


def test_build_reply_draft_signature_idempotent(monkeypatch):
    # Endet der KI-Text bereits mit der Signatur, wird sie NICHT doppelt angehaengt.
    payload = dict(REPLY_JSON)
    payload["varianten"] = [{"betreff": "Re", "antwort": "Text.\n\nGruss\nMax"}]
    monkeypatch.setattr(edraft, "llm_complete",
                        lambda *a, **k: json.dumps(payload))
    out = build_reply_draft({}, KB, "k@x.de", "s", "b", signatur="Gruss\nMax")
    assert out["antwort"].count("Gruss\nMax") == 1


# --------------------------------------------------------------------------- #
# backend.draftprep.prepare_reply_draft -- Orchestrierung
# --------------------------------------------------------------------------- #
def test_prepare_creates_draft_and_marks_original(monkeypatch):
    monkeypatch.setattr(edraft, "llm_complete", _mock_llm)
    store = InMemorySettingsStore()
    store.put("U1", "Du-Form locker", "Viele Gruesse\nMax\nSolar GmbH")
    fake = FakeGraph({"von": "k@x.de", "betreff": "Anfrage", "body": "Solar?",
                      "categories": [], "conversationId": "C1", "etag": 'W/"A"'})
    res = prepare_reply_draft(_item(), fake, categorize_yes, build_reply_draft,
                              cfg={}, knowledge=KB, settings_store=store)
    assert res.handled and res.drafted and res.patched
    assert res.category_key == "DRAFT_READY"
    # Draft am richtigen Thread angelegt + Body gesetzt.
    assert fake.created_reply_for == "M1"
    draft_id, html = fake.updated
    assert draft_id == "draft-1"
    # Signatur aus dem Store steht im (HTML-gewrappten) Draft-Body.
    assert "Max" in html and "Solar GmbH" in html
    assert html.startswith("<div>") and "<br>" in html
    # Marker-Kategorie idempotent gesetzt, mit If-Match-ETag (T9b-Muster).
    assert fake.patched == [DRAFT_READY_CATEGORY]
    assert fake.patched_etag == 'W/"A"'


def test_prepare_marker_preserves_manual_and_triage_categories(monkeypatch):
    monkeypatch.setattr(edraft, "llm_complete", _mock_llm)
    fake = FakeGraph({"von": "k@x.de", "betreff": "s", "body": "b",
                      "categories": ["Privat", TRIAGE_CAT], "conversationId": "C2"})
    res = prepare_reply_draft(_item(), fake, categorize_yes, build_reply_draft,
                              cfg={}, knowledge=KB,
                              settings_store=InMemorySettingsStore())
    # Marker kommt ZUSAETZLICH zur manuellen + zur bestehenden Triage-KI-Kategorie.
    assert fake.patched == ["Privat", TRIAGE_CAT, DRAFT_READY_CATEGORY]
    assert res.drafted is True


def test_prepare_uses_store_settings_in_prompt(monkeypatch):
    seen = {}

    def rec(cfg, system, user_msg, max_tokens=1200, timeout=90, **kw):
        seen["system"] = system
        return json.dumps(REPLY_JSON)

    monkeypatch.setattr(edraft, "llm_complete", rec)
    store = InMemorySettingsStore()
    store.put("U1", "GANZ-EIGENER-STIL-MARKER", "Gruss\nMax")
    fake = FakeGraph({"von": "k@x.de", "betreff": "s", "body": "b",
                      "categories": [], "conversationId": "C7"})
    prepare_reply_draft(_item(), fake, categorize_yes, build_reply_draft,
                        cfg={}, knowledge=KB, settings_store=store)
    # Stilprofil UND Signatur-Flag aus dem Store erreichen den Prompt.
    assert "GANZ-EIGENER-STIL-MARKER" in seen["system"]
    assert "SIGNATUR (VERBINDLICH)" in seen["system"]


def test_prepare_idempotent_when_already_marked(monkeypatch):
    called = {"llm": 0}

    def counting_llm(cfg, system, user_msg, max_tokens=1200, timeout=90, **kw):
        called["llm"] += 1
        return json.dumps(REPLY_JSON)

    monkeypatch.setattr(edraft, "llm_complete", counting_llm)
    fake = FakeGraph({"von": "k@x.de", "betreff": "s", "body": "b",
                      "categories": [DRAFT_READY_CATEGORY], "conversationId": "C3"})
    res = prepare_reply_draft(_item(), fake, categorize_yes, build_reply_draft,
                              cfg={}, knowledge=KB,
                              settings_store=InMemorySettingsStore())
    assert res.skipped_reason == "already_draft_ready"
    assert res.drafted is False
    assert fake.created_reply_for is None       # kein Zweit-Entwurf
    assert called["llm"] == 0                   # kein LLM-Call (spart Kosten)


def test_prepare_idempotent_when_thread_has_draft(monkeypatch):
    monkeypatch.setattr(edraft, "llm_complete", _mock_llm)
    fake = FakeGraph({"von": "k@x.de", "betreff": "s", "body": "b",
                      "categories": [], "conversationId": "C4"}, thread_draft=True)
    res = prepare_reply_draft(_item(), fake, categorize_yes, build_reply_draft,
                              cfg={}, knowledge=KB,
                              settings_store=InMemorySettingsStore())
    assert res.skipped_reason == "draft_exists"
    assert res.drafted is False
    assert fake.created_reply_for is None       # kein Ueberschreiben


def test_prepare_no_draft_when_no_reply_needed():
    calls = {"draft": 0}

    def spy_draft(*a, **k):
        calls["draft"] += 1
        return {"betreff": "x", "antwort": "y"}

    fake = FakeGraph({"von": "k@x.de", "betreff": "Newsletter", "body": "b",
                      "categories": [], "conversationId": "C5"})
    res = prepare_reply_draft(_item(), fake, categorize_no, spy_draft,
                              cfg={}, knowledge=KB,
                              settings_store=InMemorySettingsStore())
    assert res.skipped_reason == "no_reply_needed"
    assert res.drafted is False
    assert calls["draft"] == 0                  # Entwurf gar nicht gebaut
    assert fake.created_reply_for is None


def test_prepare_non_created_event_skipped():
    fake = FakeGraph({"von": "x", "betreff": "s", "body": "b", "categories": []})
    res = prepare_reply_draft(_item(change="updated"), fake, categorize_yes,
                              build_reply_draft, cfg={}, knowledge=KB,
                              settings_store=InMemorySettingsStore())
    assert res.handled is False and res.skipped_reason == "not_created_event"


def test_result_carries_no_mail_content(monkeypatch):
    monkeypatch.setattr(edraft, "llm_complete", _mock_llm)
    store = InMemorySettingsStore()
    store.put("U1", "Stil", "Gruss\nGeheimName")
    fake = FakeGraph({"von": "geheim@example.com", "betreff": "GeheimBetreff",
                      "body": "SensiblerInhalt", "categories": [],
                      "conversationId": "C6"})
    res = prepare_reply_draft(_item(), fake, categorize_yes, build_reply_draft,
                              cfg={}, knowledge=KB, settings_store=store)
    blob = json.dumps(res.__dict__)
    for secret in ("geheim@example.com", "GeheimBetreff", "SensiblerInhalt",
                   "GeheimName", "Guten Tag"):
        assert secret not in blob


# --------------------------------------------------------------------------- #
# to_html_body
# --------------------------------------------------------------------------- #
def test_to_html_body_escapes_and_wraps():
    html = to_html_body("Hallo <b> & Co\nZeile2")
    assert "&lt;b&gt;" in html and "&amp;" in html      # escaped
    assert "<br>" in html                                # Zeilenumbruch erhalten
    assert html.startswith("<div>") and html.endswith("</div>")
