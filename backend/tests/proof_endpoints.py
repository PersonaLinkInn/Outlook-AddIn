"""Funktionaler Nachweis: Endpunkt-Routing + Schema-Validierung + Engine-Pfad.

Faehrt /health, /draft (reply+improve), /summary, /categorize, /tasks real durch
den FastAPI-Stack (Starlette TestClient). Der LLM-Aufruf ``llm_complete`` wird in
ALLEN Engine-Modulen gepatcht (kein ANTHROPIC_API_KEY noetig), sodass Routing,
pydantic-Validierung, Fehler-Mapping und Engine-Logik REAL durchlaufen.

Auth wird hier per AUTH_DISABLED umgangen (Dev-Bypass) -- die Token-Validierung
wird separat in proof_auth.py mit einem Test-JWTS nachgewiesen.

Aufruf:  python backend/tests/proof_endpoints.py
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

# Dev-Bypass NUR fuer diesen Nachweis (Auth separat in proof_auth.py).
os.environ["AUTH_DISABLED"] = "true"
os.environ.setdefault("SERVICE_REGION", "germanywestcentral")

import engine.draft as edraft          # noqa: E402
import engine.summary as esummary      # noqa: E402
import engine.categorize as ecat       # noqa: E402
import engine.tasks as etasks          # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from backend.app import create_app     # noqa: E402

FAILS = []


def check(name, cond, detail=""):
    status = "OK  " if cond else "FAIL"
    if not cond:
        FAILS.append(name)
    print(f"  [{status}] {name}" + (f" -- {detail}" if detail else ""))


# --- LLM in allen Engine-Modulen patchen (gegroundete, schema-treue Fakes) --- #
def fake_llm_draft_reply(cfg, system, user_msg, max_tokens=1200, timeout=90):
    # Beweist Grounding: das Wissensbasis-Telefon steht im System-Prompt.
    assert "WISSENSBASIS" in system, "Wissensbasis nicht im reply-Prompt"
    assert "01234 567890" in system, "KB-Inhalt (Telefon) nicht gegroundet"
    assert "DREI VERBINDLICHE REGELN" in system, "Guardrails fehlen im Prompt"
    return json.dumps({
        "kategorie": "erstanfrage",
        "dringlichkeit": "normal",
        "antwort_noetig": True,
        "zusammenfassung": ["Erstanfrage PV-Angebot", "Satteldach Sued"],
        "varianten": [{
            "betreff": "Ihre Anfrage zur Photovoltaik-Anlage",
            "antwort": "Sehr geehrte Frau Reuter,\n\nvielen Dank fuer Ihr "
                       "Interesse. Fuer ein Angebot vereinbaren wir einen "
                       "kostenlosen Vor-Ort-Termin. Bitte nennen Sie uns Adresse, "
                       "Dachtyp und Baujahr.\n\nMit freundlichen Gruessen\n"
                       "SolarMuster GmbH"
        }],
    })


def fake_llm_draft_improve(cfg, system, user_msg, max_tokens=1200, timeout=90):
    assert "ERFINDE NICHTS" in system, "Improve-Guardrail fehlt"
    return json.dumps({"varianten": [{
        "betreff": "Rueckfrage zur Rechnung",
        "antwort": "Sehr geehrte Damen und Herren, koennten Sie mir die "
                   "Positionen meiner Rechnung erlaeutern? Mit freundlichen Gruessen"}]})


def fake_llm_summary(cfg, system, user_msg, max_tokens=1200, timeout=90):
    return json.dumps({
        "zusammenfassung": "Kunde fragt nach Status seines Auftrags; "
                           "Auftragsnummer fehlt.",
        "kernpunkte": ["Statusanfrage", "Auftragsnummer fehlt"],
        "antwortoptionen": ["Um Auftragsnummer/Name bitten",
                            "Pruefung zusagen, keinen Termin nennen"]})


def fake_llm_categorize(cfg, system, user_msg, max_tokens=1200, timeout=90):
    return json.dumps({"kategorie": "reklamation", "dringlichkeit": "hoch",
                       "antwort_noetig": True,
                       "labels": ["wechselrichter", "garantie"]})


def fake_llm_tasks(cfg, system, user_msg, max_tokens=700, timeout=90):
    # Beweist Grounding/Guardrails: No-Invention-Regel steht im System-Prompt.
    assert "ERFINDE NICHTS" in system, "Tasks-Guardrail fehlt im Prompt"
    # Eine konkrete, aus mail_01 (PV-Erstanfrage) belegbare Aufgabe; faelligkeit
    # null (kein Datum im Text -> nichts geraten), zuweisung_vorschlag null (MVP).
    return json.dumps({"tasks": [{
        "titel": "Unverbindliches Angebot fuer PV-Anlage erstellen",
        "faelligkeit": None,
        "zuweisung_vorschlag": None,
        "quelle": "...wuerden gern ein unverbindliches Angebot erhalten..."}]})


def main():
    mails = json.loads((ROOT / "tests" / "spike_b" / "test_mails.json")
                       .read_text(encoding="utf-8"))
    m1 = next(m for m in mails if m["id"] == "mail_01")   # Erstanfrage PV
    m3 = next(m for m in mails if m["id"] == "mail_03")   # Reklamation

    app = create_app()
    client = TestClient(app)

    print("== /health (ohne Auth) ==")
    r = client.get("/health")
    check("health 200", r.status_code == 200, str(r.status_code))
    check("health region", r.json().get("region") == "germanywestcentral",
          r.json().get("region"))

    print("== /draft mode=reply (Testmail mail_01, gegroundet) ==")
    edraft.llm_complete = fake_llm_draft_reply
    r = client.post("/draft", json={
        "mail": {"von": m1["von"], "betreff": m1["betreff"], "body": m1["body"]},
        "options": {"ton": "freundlich", "laenge": "mittel", "sprache": "de",
                    "varianten": 1, "mode": "reply"}})
    check("draft 200", r.status_code == 200, str(r.status_code))
    d = r.json() if r.status_code == 200 else {}
    check("draft ki_generiert=true", d.get("ki_generiert") is True)
    check("draft kategorie=erstanfrage", d.get("kategorie") == "erstanfrage",
          d.get("kategorie"))
    check("draft varianten nicht leer", bool(d.get("varianten")))
    check("draft top-level betreff==variante1",
          d.get("betreff") == (d.get("varianten") or [{}])[0].get("betreff"))
    check("draft antwort enthaelt Anrede",
          "Reuter" in (d.get("antwort") or ""))

    print("== /draft mode=improve ==")
    edraft.llm_complete = fake_llm_draft_improve
    r = client.post("/draft", json={
        "mail": {"von": "", "betreff": "Rechnung", "body": ""},
        "options": {"mode": "improve"},
        "nutzer_text": "hallo ich versteh meine rechnung nicht bitte erklaeren"})
    check("improve 200", r.status_code == 200, str(r.status_code))
    check("improve mode=improve", r.json().get("mode") == "improve")

    print("== /draft mode=improve OHNE nutzer_text -> 422 ==")
    r = client.post("/draft", json={
        "mail": {"von": "", "betreff": "x", "body": ""},
        "options": {"mode": "improve"}})
    check("improve ohne text -> 422", r.status_code == 422, str(r.status_code))
    check("422 strukturierter Fehler",
          r.json().get("error", {}).get("code") == "missing_nutzer_text")

    print("== /summary ==")
    esummary.llm_complete = fake_llm_summary
    r = client.post("/summary", json={"thread": [
        {"von": "Daniel Vogt", "betreff": "Status?", "body": "Wie ist der Stand?"},
        {"von": "SolarMuster", "betreff": "AW: Status?", "body": "Wir pruefen."}],
        "sprache": "de"})
    check("summary 200", r.status_code == 200, str(r.status_code))
    s = r.json() if r.status_code == 200 else {}
    check("summary ki_generiert", s.get("ki_generiert") is True)
    check("summary kernpunkte vorhanden", bool(s.get("kernpunkte")))
    check("summary antwortoptionen vorhanden", bool(s.get("antwortoptionen")))

    print("== /categorize (Testmail mail_03) ==")
    ecat.llm_complete = fake_llm_categorize
    r = client.post("/categorize", json={
        "mail": {"von": m3["von"], "betreff": m3["betreff"], "body": m3["body"]},
        "sprache": "de"})
    check("categorize 200", r.status_code == 200, str(r.status_code))
    c = r.json() if r.status_code == 200 else {}
    check("categorize kategorie=reklamation", c.get("kategorie") == "reklamation",
          c.get("kategorie"))
    check("categorize dringlichkeit=hoch", c.get("dringlichkeit") == "hoch")
    check("categorize labels vorhanden", bool(c.get("labels")))

    print("== /tasks (Engine-Pfad, LLM gemockt) ==")
    etasks.llm_complete = fake_llm_tasks
    r = client.post("/tasks", json={
        "mail": {"von": m1["von"], "betreff": m1["betreff"], "body": m1["body"]}})
    check("tasks 200", r.status_code == 200, str(r.status_code))
    t = r.json() if r.status_code == 200 else {}
    check("tasks status=ok", t.get("status") == "ok", t.get("status"))
    check("tasks ki_generiert", t.get("ki_generiert") is True)
    check("tasks enthaelt erkannte Aufgabe", bool(t.get("tasks")))
    check("task hat titel+quelle",
          all((task.get("titel") and task.get("quelle"))
              for task in t.get("tasks", [])))
    check("task faelligkeit/zuweisung null (nichts geraten)",
          all(task.get("faelligkeit") is None
              and task.get("zuweisung_vorschlag") is None
              for task in t.get("tasks", [])))

    print("== Validierung: ungueltiges Enum -> 422 ==")
    r = client.post("/draft", json={
        "mail": {"von": "", "betreff": "x", "body": "y"},
        "options": {"ton": "aggressiv"}})
    check("ungueltiges ton -> 422", r.status_code == 422, str(r.status_code))
    check("422 code=invalid_request",
          r.json().get("error", {}).get("code") == "invalid_request")

    print("== 429-Durchreichung der Engine ==")
    import urllib.error

    def fake_429(cfg, system, user_msg, max_tokens=1200, timeout=90):
        raise urllib.error.HTTPError("u", 429, "Too Many Requests", {}, None)
    edraft.llm_complete = fake_429
    r = client.post("/draft", json={
        "mail": {"von": "", "betreff": "x", "body": "y"},
        "options": {"mode": "reply"}})
    check("engine 429 -> 429", r.status_code == 429, str(r.status_code))
    check("429 code=rate_limited",
          r.json().get("error", {}).get("code") == "rate_limited")
    check("429 Retry-After Header", r.headers.get("Retry-After") == "30")

    print("== Korrelations-ID im Response-Header ==")
    r = client.get("/health")
    check("X-Correlation-ID gesetzt", bool(r.headers.get("X-Correlation-ID")))

    print()
    if FAILS:
        print(f"ERGEBNIS: {len(FAILS)} FEHLGESCHLAGEN -> {FAILS}")
        sys.exit(1)
    print("ERGEBNIS: ALLE CHECKS GRUEN")


if __name__ == "__main__":
    main()
