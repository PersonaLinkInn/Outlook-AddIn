"""Backend-Endpunkt-Tests (FastAPI TestClient).

Faehrt /draft /summary /categorize /tasks /health real durch den ASGI-Stack.
Auth lokal via AUTH_DISABLED (injizierte Settings) -- die Token-Validierung wird
separat in test_backend_auth.py mit Test-JWKS nachgewiesen. LLM via gepatchtem
``llm_complete`` in den Engine-Modulen (kein ANTHROPIC_API_KEY, kein Netz).
"""
import urllib.error

import pytest
from fastapi.testclient import TestClient

import engine.categorize as ecat
import engine.draft as edraft
import engine.style as estyle
import engine.summary as esummary
import engine.tasks as etasks
from backend.app import create_app
from backend.config import Settings

from conftest import (fake_llm_categorize, fake_llm_improve, fake_llm_reply,
                      fake_llm_summary, fake_llm_tasks)


@pytest.fixture
def client():
    """App mit AUTH_DISABLED (Dev-Bypass) + Default-Wissensbasis."""
    settings = Settings(auth_disabled=True, region="germanywestcentral")
    return TestClient(create_app(settings=settings))


@pytest.fixture
def mail_payload(test_mails):
    m = next(m for m in test_mails if m["id"] == "mail_01")
    return {"von": m["von"], "betreff": m["betreff"], "body": m["body"]}


# --------------------------------------------------------------------------- #
# /health
# --------------------------------------------------------------------------- #
def test_health_ok_and_region(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["region"] == "germanywestcentral"
    # T13: /health macht den Wissensbasis-Zustand sichtbar ("ok (N Zeichen)"/"LEER").
    assert body["wissensbasis"].startswith("ok (")


def test_health_has_correlation_id_header(client):
    r = client.get("/health")
    assert r.headers.get("X-Correlation-ID")


def test_correlation_id_is_echoed(client):
    r = client.get("/health", headers={"X-Correlation-ID": "my-cid-123"})
    assert r.headers.get("X-Correlation-ID") == "my-cid-123"


# --------------------------------------------------------------------------- #
# /draft
# --------------------------------------------------------------------------- #
def test_draft_reply_ok(client, monkeypatch, mail_payload):
    monkeypatch.setattr(edraft, "llm_complete", fake_llm_reply)
    r = client.post("/draft", json={
        "mail": mail_payload,
        "options": {"ton": "freundlich", "laenge": "mittel", "sprache": "de",
                    "varianten": 1, "mode": "reply"}})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["ki_generiert"] is True
    assert d["mode"] == "reply"
    assert d["kategorie"] == "erstanfrage"
    assert d["varianten"], "varianten duerfen nicht leer sein"
    assert d["betreff"] == d["varianten"][0]["betreff"]   # rueckwaertskompatibel
    assert "Reuter" in d["antwort"]


def test_draft_improve_ok(client, monkeypatch):
    monkeypatch.setattr(edraft, "llm_complete", fake_llm_improve)
    r = client.post("/draft", json={
        "mail": {"von": "", "betreff": "Rechnung", "body": ""},
        "options": {"mode": "improve"},
        "nutzer_text": "hallo ich versteh meine rechnung nicht"})
    assert r.status_code == 200, r.text
    assert r.json()["mode"] == "improve"
    assert r.json()["ki_generiert"] is True


def test_draft_improve_without_nutzer_text_422(client):
    r = client.post("/draft", json={
        "mail": {"von": "", "betreff": "x", "body": ""},
        "options": {"mode": "improve"}})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "missing_nutzer_text"


def test_draft_invalid_ton_enum_422(client):
    r = client.post("/draft", json={
        "mail": {"von": "", "betreff": "x", "body": "y"},
        "options": {"ton": "aggressiv"}})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_request"


def test_draft_varianten_out_of_range_422(client):
    """varianten ist auf 1..3 begrenzt (Field ge/le) -> 4 ist 422."""
    r = client.post("/draft", json={
        "mail": {"von": "", "betreff": "x", "body": "y"},
        "options": {"varianten": 4}})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_request"


def test_draft_unknown_field_forbidden_422(client):
    """extra='forbid' auf den Schemas -> unbekanntes Feld wird abgelehnt."""
    r = client.post("/draft", json={
        "mail": {"von": "", "betreff": "x", "body": "y", "geheim": "leak"}})
    assert r.status_code == 422


def test_draft_error_payload_has_correlation_id(client):
    r = client.post("/draft", json={
        "mail": {"von": "", "betreff": "x", "body": "y"},
        "options": {"ton": "aggressiv"}})
    assert r.json()["error"].get("correlation_id")


# --------------------------------------------------------------------------- #
# /summary
# --------------------------------------------------------------------------- #
def test_summary_ok(client, monkeypatch):
    monkeypatch.setattr(esummary, "llm_complete", fake_llm_summary)
    r = client.post("/summary", json={"thread": [
        {"von": "Daniel Vogt", "betreff": "Status?", "body": "Wie ist der Stand?"},
        {"von": "SolarMuster", "betreff": "AW", "body": "Wir pruefen."}],
        "sprache": "de"})
    assert r.status_code == 200, r.text
    s = r.json()
    assert s["ki_generiert"] is True
    assert s["kernpunkte"]
    assert s["antwortoptionen"]


def test_summary_empty_thread_422(client):
    r = client.post("/summary", json={"thread": [], "sprache": "de"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_request"


# --------------------------------------------------------------------------- #
# /categorize
# --------------------------------------------------------------------------- #
def test_categorize_ok(client, monkeypatch, test_mails):
    monkeypatch.setattr(ecat, "llm_complete", fake_llm_categorize)
    m = next(m for m in test_mails if m["id"] == "mail_03")
    r = client.post("/categorize", json={
        "mail": {"von": m["von"], "betreff": m["betreff"], "body": m["body"]},
        "sprache": "de"})
    assert r.status_code == 200, r.text
    c = r.json()
    assert c["kategorie"] == "reklamation"
    assert c["dringlichkeit"] == "hoch"
    assert c["labels"]


# --------------------------------------------------------------------------- #
# /tasks (Phase 3: echte LLM-Extraktion, hier gemockt -> status=="ok")
# --------------------------------------------------------------------------- #
def test_tasks_stub(client, monkeypatch, mail_payload):
    """Frueher Stub (status=="stub", leere Liste); ab WS3-1 echte Extraktion.
    LLM via ``engine.tasks.llm_complete`` gemockt -> status=="ok", Schema haelt,
    KI-Kennzeichnung gesetzt, keine Personen-Zuweisung."""
    monkeypatch.setattr(etasks, "llm_complete", fake_llm_tasks)
    r = client.post("/tasks", json={"mail": mail_payload})
    assert r.status_code == 200, r.text
    t = r.json()
    assert t["status"] == "ok"
    assert t["ki_generiert"] is True
    assert isinstance(t["tasks"], list) and t["tasks"]
    for task in t["tasks"]:
        assert task["titel"]                       # Pflichtfeld
        assert "quelle" in task                    # Grounding-Beleg
        assert task["zuweisung_vorschlag"] is None  # MVP: keine KI-Zuweisung


# --------------------------------------------------------------------------- #
# /style-profile (T15: Schreibstil aus gesendeten Mails; LLM gemockt)
# --------------------------------------------------------------------------- #
def fake_llm_style(cfg, system, user_msg, max_tokens=1200, timeout=90, **kw):
    return '{"stil_profil": "- Anrede: Hallo [Name]\\n- Abschluss: Beste Gruesse"}'


def test_style_profile_ok(client, monkeypatch):
    monkeypatch.setattr(estyle, "llm_complete", fake_llm_style)
    r = client.post("/style-profile", json={
        "samples": ["Hallo, anbei das Angebot. Beste Gruesse", "Danke fuer Ihre Anfrage."],
        "sprache": "de"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["ki_generiert"] is True
    assert d["analysierte"] == 2
    assert "Beste Gruesse" in d["stil_profil"]


def test_style_profile_empty_samples_422(client):
    """min_length=1 auf samples -> leere Liste ist 422 (kein LLM-Call)."""
    r = client.post("/style-profile", json={"samples": [], "sprache": "de"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_request"


def test_style_profile_too_many_samples_422(client):
    """max_length=40 auf samples -> 41 Proben werden abgelehnt (Datenminimierung)."""
    r = client.post("/style-profile", json={"samples": ["x"] * 41})
    assert r.status_code == 422


def test_style_profile_unknown_field_forbidden_422(client):
    r = client.post("/style-profile", json={
        "samples": ["x"], "postfach": "leak@example.com"})
    assert r.status_code == 422


# --------------------------------------------------------------------------- #
# /settings (L2-Grundlage: server-seitige Schreibstil-Ablage; In-Memory-Store)
# --------------------------------------------------------------------------- #
def test_settings_default_empty(client):
    """Frischer Nutzer -> leere Defaults (kein Store-Eintrag)."""
    r = client.get("/settings")
    assert r.status_code == 200, r.text
    assert r.json() == {"stil_profil": "", "signatur": ""}


def test_settings_put_then_get_roundtrip(client):
    """PUT legt ab, GET liest exakt zurueck (gleiche App -> gleicher Store)."""
    body = {"stil_profil": "- Anrede: Hallo [Name]\n- Abschluss: Beste Gruesse",
            "signatur": "Max Mustermann\nSolarMuster GmbH"}
    r = client.put("/settings", json=body)
    assert r.status_code == 200, r.text
    assert r.json() == body                     # PUT echot die abgelegten Werte
    r2 = client.get("/settings")
    assert r2.status_code == 200
    assert r2.json() == body                     # GET liefert dasselbe


def test_settings_put_partial_defaults(client):
    """Fehlende Felder fallen auf leere Defaults (str = "")."""
    r = client.put("/settings", json={"signatur": "Nur Signatur"})
    assert r.status_code == 200, r.text
    assert r.json() == {"stil_profil": "", "signatur": "Nur Signatur"}


def test_settings_put_empty_body_ok(client):
    """Leerer Body ist gueltig (beide Felder Default "")."""
    r = client.put("/settings", json={})
    assert r.status_code == 200, r.text
    assert r.json() == {"stil_profil": "", "signatur": ""}


def test_settings_unknown_field_forbidden_422(client):
    """extra='forbid' -> unbekanntes Feld wird abgelehnt."""
    r = client.put("/settings", json={"stil_profil": "x", "postfach": "leak@x.de"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_request"


def test_settings_stil_profil_too_long_422(client):
    """max_length=6000 auf stil_profil -> 6001 Zeichen sind 422 (Datenminimierung)."""
    r = client.put("/settings", json={"stil_profil": "x" * 6001})
    assert r.status_code == 422


def test_settings_signatur_too_long_422(client):
    """max_length=1200 auf signatur -> 1201 Zeichen sind 422."""
    r = client.put("/settings", json={"signatur": "y" * 1201})
    assert r.status_code == 422


def test_settings_injected_store_is_used(client):
    """Tests koennen app.state.settings_store durch einen Fake ersetzen."""
    from backend.settings_store import InMemorySettingsStore
    fake = InMemorySettingsStore()
    fake.put("local-dev", "vorbelegt", "sig")
    client.app.state.settings_store = fake
    r = client.get("/settings")
    assert r.status_code == 200
    assert r.json() == {"stil_profil": "vorbelegt", "signatur": "sig"}


def test_settings_requires_auth(test_validator):
    """/settings ist NICHT in EXEMPT_PATHS: ohne Token -> 401 (GET und PUT)."""
    from conftest import APP_ID
    settings = Settings(backend_app_id=APP_ID, region="germanywestcentral")
    c = TestClient(create_app(settings=settings, validator=test_validator))
    assert c.get("/settings").status_code == 401
    assert c.put("/settings", json={"stil_profil": "x"}).status_code == 401


def test_settings_uses_oid_claim_and_isolates_users(test_validator):
    """Mit echtem Token B ist der RowKey der OID-Claim; verschiedene OIDs sind
    getrennt (kein Cross-User-Leak). Nutzt den injizierten Test-Validator
    (Signaturpruefung gegen den Test-Public-Key, kein Netz)."""
    from conftest import APP_ID, make_token
    settings = Settings(backend_app_id=APP_ID, region="germanywestcentral")
    c = TestClient(create_app(settings=settings, validator=test_validator))

    tok_a = make_token(oid="oid-user-a")
    tok_b = make_token(oid="oid-user-b")
    r = c.put("/settings", json={"stil_profil": "A-Stil", "signatur": "A-Sig"},
              headers={"Authorization": f"Bearer {tok_a}"})
    assert r.status_code == 200, r.text
    # Nutzer B sieht NICHT die Daten von A.
    r2 = c.get("/settings", headers={"Authorization": f"Bearer {tok_b}"})
    assert r2.json() == {"stil_profil": "", "signatur": ""}
    # Nutzer A liest seine eigenen Daten zurueck.
    r3 = c.get("/settings", headers={"Authorization": f"Bearer {tok_a}"})
    assert r3.json() == {"stil_profil": "A-Stil", "signatur": "A-Sig"}


# --------------------------------------------------------------------------- #
# Fehler-/Backoff-Durchreichung
# --------------------------------------------------------------------------- #
def test_engine_429_passthrough(client, monkeypatch):
    def fake_429(cfg, system, user_msg, max_tokens=1200, timeout=90, **kw):
        raise urllib.error.HTTPError("u", 429, "Too Many", {}, None)
    monkeypatch.setattr(edraft, "llm_complete", fake_429)
    r = client.post("/draft", json={
        "mail": {"von": "", "betreff": "x", "body": "y"},
        "options": {"mode": "reply"}})
    assert r.status_code == 429
    assert r.json()["error"]["code"] == "rate_limited"
    assert r.headers.get("Retry-After") == "30"


def test_engine_runtime_error_maps_to_502(client, monkeypatch):
    """Engine-Konfigurationsfehler -> 502 engine_unavailable (generisch)."""
    def boom(cfg, system, user_msg, max_tokens=1200, timeout=90, **kw):
        raise RuntimeError("provider nicht konfiguriert")
    monkeypatch.setattr(edraft, "llm_complete", boom)
    r = client.post("/draft", json={
        "mail": {"von": "", "betreff": "x", "body": "y"},
        "options": {"mode": "reply"}})
    assert r.status_code == 502
    assert r.json()["error"]["code"] == "engine_unavailable"


def test_engine_bad_json_maps_to_502(client, monkeypatch):
    """LLM liefert kein gueltiges JSON -> 502 engine_bad_response."""
    monkeypatch.setattr(edraft, "llm_complete",
                        lambda *a, **k: "das ist kein json")
    r = client.post("/draft", json={
        "mail": {"von": "", "betreff": "x", "body": "y"},
        "options": {"mode": "reply"}})
    assert r.status_code == 502
    assert r.json()["error"]["code"] == "engine_bad_response"
