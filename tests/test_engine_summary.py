"""Unit-Tests: summarize_thread (engine/summary.py). LLM gepatcht."""
import json

import engine.summary as esummary
from engine.summary import summarize_thread


def _fake(payload):
    def f(cfg, system, user_msg, max_tokens=1200, timeout=90):
        f.system = system
        f.user = user_msg
        return json.dumps(payload)
    return f


PAYLOAD = {
    "zusammenfassung": "Kunde fragt nach Status; Auftragsnummer fehlt.",
    "kernpunkte": ["Statusanfrage", "Auftragsnummer fehlt"],
    "antwortoptionen": ["Um Auftragsnummer bitten", "Pruefung zusagen"],
}


def test_summary_contract(monkeypatch):
    fake = _fake(PAYLOAD)
    monkeypatch.setattr(esummary, "llm_complete", fake)
    thread = [
        {"von": "Daniel Vogt", "betreff": "Status?", "body": "Wie ist der Stand?"},
        {"von": "SolarMuster", "betreff": "AW", "body": "Wir pruefen."},
    ]
    r = summarize_thread({}, thread, knowledge="", sprache="de")
    assert r["ki_generiert"] is True
    assert r["sprache"] == "de"
    assert r["zusammenfassung"].startswith("Kunde fragt")
    assert r["kernpunkte"] == ["Statusanfrage", "Auftragsnummer fehlt"]
    assert len(r["antwortoptionen"]) == 2


def test_summary_flattens_thread_into_prompt(monkeypatch):
    """Der Thread-Verlauf landet nummeriert im User-Prompt."""
    fake = _fake(PAYLOAD)
    monkeypatch.setattr(esummary, "llm_complete", fake)
    summarize_thread({}, [
        {"von": "A", "betreff": "x", "body": "Erste Nachricht"},
        {"von": "B", "betreff": "y", "body": "Zweite Nachricht"}])
    assert "Erste Nachricht" in fake.user
    assert "Zweite Nachricht" in fake.user
    assert "[Nachricht 1]" in fake.user and "[Nachricht 2]" in fake.user


def test_summary_accepts_plain_string_thread(monkeypatch):
    fake = _fake(PAYLOAD)
    monkeypatch.setattr(esummary, "llm_complete", fake)
    r = summarize_thread({}, "Ein einzelner Verlaufstext als String.")
    assert r["ki_generiert"] is True
    assert "Ein einzelner Verlaufstext" in fake.user


def test_summary_with_knowledge_grounds_options(monkeypatch):
    """Mit Wissensbasis wird ein KB-Block in den System-Prompt aufgenommen."""
    fake = _fake(PAYLOAD)
    monkeypatch.setattr(esummary, "llm_complete", fake)
    summarize_thread({}, [{"von": "A", "betreff": "x", "body": "Frage"}],
                     knowledge="SolarMuster Hotline 01234 567891")
    assert "WISSENSBASIS" in fake.system
    assert "Hotline 01234 567891" in fake.system


def test_summary_handles_missing_fields(monkeypatch):
    """Fehlen Felder in der LLM-Antwort, liefert die Funktion sichere Defaults."""
    monkeypatch.setattr(esummary, "llm_complete",
                        lambda *a, **k: json.dumps({}))
    r = summarize_thread({}, [{"body": "x"}])
    assert r["zusammenfassung"] == ""
    assert r["kernpunkte"] == []
    assert r["antwortoptionen"] == []
    assert r["ki_generiert"] is True
