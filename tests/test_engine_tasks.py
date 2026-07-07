"""Unit-Tests: extract_tasks-Vertrag (engine/tasks.py).

Phase 3 / WS3-4: extract_tasks ist KEIN Stub mehr, sondern echte LLM-Extraktion.
Frueher koppelten diese Tests an den LLM-freien Stub-Pfad (status=="stub",
tasks==[]); ohne ANTHROPIC_API_KEY laeuft jetzt der echte LLM-Pfad ins Netz/502.
Daher wird ``engine.tasks.llm_complete`` gemockt (conftest ``fake_llm_*``) und
gegen die neue Realitaet (status=="ok") geprueft. Kein Engine-Bug -- nur die
Test-Kopplung wurde an WS3-1 angepasst.
"""
import engine.tasks as etasks
from engine.tasks import TASK_SCHEMA_BEISPIEL, extract_tasks

from conftest import fake_llm_tasks, fake_llm_tasks_empty


def test_stub_contract_shape(monkeypatch):
    """Aufgabe erkannt -> nicht-leere, vertragskonforme Liste; status=="ok".
    Mail ohne Aufgabe -> leere Liste (Guardrail: nichts erfunden)."""
    # 1) Aufgabe erkannt
    monkeypatch.setattr(etasks, "llm_complete", fake_llm_tasks)
    r = extract_tasks({}, "kunde@x.de", "Angebot", "Bitte Angebot erstellen")
    assert r["ki_generiert"] is True
    assert r["status"] == "ok"              # frueher "stub" (Phase 1)
    assert r["tasks"], "Aufgabe muss erkannt werden"
    assert all(t["titel"] and "quelle" in t for t in r["tasks"])
    assert isinstance(r["hinweis"], str) and r["hinweis"]

    # 2) keine Aufgabe -> leere Liste (Guardrail)
    monkeypatch.setattr(etasks, "llm_complete", fake_llm_tasks_empty)
    r2 = extract_tasks({}, "kunde@x.de", "Danke", "Vielen Dank, alles bestens!")
    assert r2["status"] == "ok"
    assert r2["tasks"] == []                # leer -> nichts erfunden (Guardrail)


def test_stub_signature_stable_accepts_source_args(monkeypatch):
    """Signatur traegt cfg/sender/subject/body (ab Phase 3 unveraendert nutzbar)."""
    monkeypatch.setattr(etasks, "llm_complete", fake_llm_tasks)
    r = extract_tasks({"ai_provider": "anthropic"}, "a@b.de", "betreff", "body")
    assert set(["ki_generiert", "tasks", "status", "hinweis"]) == set(r)


def test_schema_example_matches_target_fields():
    """Das Beispiel-Element dokumentiert das finale Task-Schema fuer Konsumenten."""
    assert set(TASK_SCHEMA_BEISPIEL) == {
        "titel", "faelligkeit", "zuweisung_vorschlag", "quelle"}
    assert TASK_SCHEMA_BEISPIEL["titel"]
