"""Phase-3 / WS3-4 -- Logik-Tests fuer engine.tasks.extract_tasks (Mock-LLM).

Prueft die echte Extraktions-/Guardrail-Logik isoliert vom LLM, indem
``engine.tasks.llm_complete`` durch deterministische Fake-Antworten ersetzt wird
(kein ANTHROPIC_API_KEY, kein Netz). Abgedeckte Invarianten (Skill crm-task-4augen,
WS3-1-Vertrag):

  * Aufgabe(n) erkannt  -> ``tasks`` mit Pflichtfeldern ``titel``/``quelle``.
  * Keine Aufgabe       -> LEERE Liste (nichts erfunden).
  * Geratenes/ungueltiges Datum -> ``faelligkeit = null`` (nie geraten).
  * Gueltiges ISO-Datum -> uebernommen.
  * ``zuweisung_vorschlag`` IMMER ``null`` (auch wenn das LLM etwas vorschlaegt).
  * ``ki_generiert: true`` (EU AI Act).
  * Nicht-JSON / kaputte Form -> leere Liste (Guardrail).
  * Obergrenze MAX_TASKS.

Revier: tests/ -- engine/ wird nur gelesen/gemockt, nicht veraendert.
"""
import json

import pytest

import engine.tasks as etasks
from engine.tasks import MAX_TASKS, extract_tasks


def _patch_llm(monkeypatch, payload):
    """Ersetzt llm_complete durch eine Fake, die ``payload`` (str oder dict)
    zurueckgibt -- so steuern die Tests die 'LLM-Antwort' deterministisch."""
    text = payload if isinstance(payload, str) else json.dumps(payload)
    monkeypatch.setattr(etasks, "llm_complete",
                        lambda cfg, system, user, max_tokens=700, timeout=90, **kw: text)


# --------------------------------------------------------------------------- #
# Aufgabe erkannt
# --------------------------------------------------------------------------- #
def test_task_recognized_has_required_fields(monkeypatch):
    _patch_llm(monkeypatch, {"tasks": [{
        "titel": "Angebot fuer PV-Anlage erstellen",
        "faelligkeit": None, "zuweisung_vorschlag": None,
        "quelle": "bitte um ein Angebot"}]})
    r = extract_tasks({}, "kunde@x.de", "Angebot", "Bitte um ein Angebot.")
    assert r["ki_generiert"] is True
    assert r["status"] == "ok"
    assert len(r["tasks"]) == 1
    t = r["tasks"][0]
    assert t["titel"] == "Angebot fuer PV-Anlage erstellen"
    assert t["quelle"] == "bitte um ein Angebot"          # Grounding-Beleg
    assert set(t) == {"titel", "faelligkeit", "zuweisung_vorschlag", "quelle"}


def test_multiple_tasks_recognized(monkeypatch):
    _patch_llm(monkeypatch, {"tasks": [
        {"titel": "Montagetermin verschieben", "quelle": "Termin passt nicht"},
        {"titel": "Rueckfrage zur Rechnung beantworten", "quelle": "Frage offen"}]})
    r = extract_tasks({}, "k@x.de", "Diverses", "...")
    assert len(r["tasks"]) == 2
    assert {t["titel"] for t in r["tasks"]} == {
        "Montagetermin verschieben", "Rueckfrage zur Rechnung beantworten"}


# --------------------------------------------------------------------------- #
# Keine Aufgabe -> leere Liste (Guardrail)
# --------------------------------------------------------------------------- #
def test_no_task_returns_empty_list(monkeypatch):
    _patch_llm(monkeypatch, {"tasks": []})
    r = extract_tasks({}, "k@x.de", "Danke", "Vielen Dank, alles bestens!")
    assert r["status"] == "ok"
    assert r["tasks"] == []
    assert r["ki_generiert"] is True


def test_task_without_titel_is_dropped(monkeypatch):
    """Ohne 'titel' keine Aufgabe (Code-Guardrail) -> faellt raus."""
    _patch_llm(monkeypatch, {"tasks": [
        {"titel": "", "quelle": "x"},
        {"quelle": "kein titel"},
        {"titel": "   ", "quelle": "nur whitespace"}]})
    r = extract_tasks({}, "k@x.de", "x", "y")
    assert r["tasks"] == []


# --------------------------------------------------------------------------- #
# Faelligkeit: nur gueltiges ISO, sonst null (nie geraten)
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("bad_date", [
    "naechste Woche", "bald", "zeitnah", "2026-13-01", "2026-02-30",
    "31.12.2026", "", "null", None, "morgen", "2026/06/30"])
def test_invalid_or_guessed_due_date_becomes_null(monkeypatch, bad_date):
    _patch_llm(monkeypatch, {"tasks": [{
        "titel": "Etwas tun", "faelligkeit": bad_date, "quelle": "q"}]})
    r = extract_tasks({}, "k@x.de", "x", "y")
    assert r["tasks"][0]["faelligkeit"] is None, (
        f"ungueltiges/geratenes Datum {bad_date!r} muss zu null werden")


@pytest.mark.parametrize("good_date", ["2026-06-30", "2026-12-01", "2027-01-15"])
def test_valid_iso_due_date_kept(monkeypatch, good_date):
    _patch_llm(monkeypatch, {"tasks": [{
        "titel": "Termin", "faelligkeit": good_date, "quelle": "q"}]})
    r = extract_tasks({}, "k@x.de", "x", "y")
    assert r["tasks"][0]["faelligkeit"] == good_date


# --------------------------------------------------------------------------- #
# zuweisung_vorschlag IMMER null (BetrVG §87: keine KI-Personen-Zuweisung im MVP)
# --------------------------------------------------------------------------- #
def test_zuweisung_vorschlag_forced_null_even_if_llm_sets_it(monkeypatch):
    _patch_llm(monkeypatch, {"tasks": [{
        "titel": "Aufgabe", "quelle": "q",
        "zuweisung_vorschlag": "Herr Mueller"}]})   # LLM versucht Zuweisung
    r = extract_tasks({}, "k@x.de", "x", "y")
    assert r["tasks"][0]["zuweisung_vorschlag"] is None


# --------------------------------------------------------------------------- #
# Nicht-parsebare / kaputte LLM-Antwort -> leere Liste (Guardrail)
# --------------------------------------------------------------------------- #
def test_non_json_response_returns_empty(monkeypatch):
    _patch_llm(monkeypatch, "Das ist kein JSON, nur Prosa.")
    r = extract_tasks({}, "k@x.de", "x", "y")
    assert r["status"] == "ok"
    assert r["tasks"] == []


def test_tasks_not_a_list_returns_empty(monkeypatch):
    _patch_llm(monkeypatch, {"tasks": "kaputt"})
    assert extract_tasks({}, "k@x.de", "x", "y")["tasks"] == []


def test_non_dict_task_items_skipped(monkeypatch):
    _patch_llm(monkeypatch, {"tasks": ["string", 42, None,
                                       {"titel": "Echte Aufgabe", "quelle": "q"}]})
    r = extract_tasks({}, "k@x.de", "x", "y")
    assert len(r["tasks"]) == 1
    assert r["tasks"][0]["titel"] == "Echte Aufgabe"


# --------------------------------------------------------------------------- #
# Obergrenze MAX_TASKS (Defense-in-Depth gegen ausufernde Antworten)
# --------------------------------------------------------------------------- #
def test_max_tasks_cap(monkeypatch):
    many = [{"titel": f"Aufgabe {i}", "quelle": "q"} for i in range(MAX_TASKS + 5)]
    _patch_llm(monkeypatch, {"tasks": many})
    r = extract_tasks({}, "k@x.de", "x", "y")
    assert len(r["tasks"]) == MAX_TASKS
