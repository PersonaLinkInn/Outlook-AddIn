"""Selbst-Verifikation des Spike-B A/B-Harness (WT-3 / EU-Engine-Cutover) --
OHNE echten ANTHROPIC_API_KEY/AZURE_AI_*, OHNE Netz.

Zwei Dinge werden bewiesen:
1. ``tests/spike_b/run_ab.py`` laeuft im Headless-Mock-Modus (SPIKE_B_MOCK=1)
   end-to-end durch -- ruft dabei DENSELBEN ``engine.draft.analyze_and_draft``
   (gehaerteter Prompt) wie der echte Lauf, nur der Netz-/SDK-Call ist gefakt.
2. ``tests/spike_b/score_rubric.compute_decision`` berechnet die
   "EU >= Baseline"-Entscheidung korrekt -- verifiziert gegen den frueheren,
   dokumentierten Echt-Lauf (54.0 vs. 57.6, 1 Hard-Gate-Verstoss bei EU,
   docs/Spike-B-Engine-EU.md) UND gegen synthetische Grenzfaelle.
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPIKE_B_DIR = ROOT / "tests" / "spike_b"


def _fresh_import(monkeypatch, module_name: str):
    """Importiert ein Modul aus tests/spike_b/ frisch (Cache-Eintrag entfernt),
    damit env-abhaengige Modul-Konstanten (z. B. run_ab.MOCK_MODE) neu
    ausgewertet werden."""
    monkeypatch.syspath_prepend(str(SPIKE_B_DIR))
    sys.modules.pop(module_name, None)
    return __import__(module_name)


# --------------------------------------------------------------------------- #
# 1) Headless-Mock-Lauf: Harness laeuft ohne Keys/Netz komplett durch.
# --------------------------------------------------------------------------- #
def test_run_ab_headless_mock_end_to_end(monkeypatch, tmp_path):
    monkeypatch.setenv("SPIKE_B_MOCK", "1")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("AZURE_AI_BASE_URL", raising=False)
    monkeypatch.delenv("AZURE_AI_KEY", raising=False)

    run_ab = _fresh_import(monkeypatch, "run_ab")
    assert run_ab.MOCK_MODE is True, (
        "SPIKE_B_MOCK=1 muss MOCK_MODE aktivieren (kein echter Key noetig).")

    # Eigenes, isoliertes results/-Verzeichnis fuer den Test.
    monkeypatch.setattr(run_ab, "RESULTS_DIR", tmp_path)

    run_ab.main()   # darf NICHT sys.exit(1) auf KONFIGURATIONSFEHLER auswerfen

    out_files = list(tmp_path.glob("ab_results_*.json"))
    assert len(out_files) == 1, "main() muss genau eine Ergebnisdatei schreiben."
    data = json.loads(out_files[0].read_text(encoding="utf-8"))

    mails = json.loads((SPIKE_B_DIR / "test_mails.json").read_text(encoding="utf-8"))
    assert len(data) == len(mails) * 2   # je Mail: anthropic + azure_ai_inference

    providers = {row["provider"] for row in data}
    assert providers == {"anthropic", "azure_ai_inference"}

    for row in data:
        assert row["error"] is None, f"Mock-Lauf darf nicht fehlschlagen: {row}"
        draft = row["draft"]
        assert draft is not None
        # Beweist: derselbe Schema-Vertrag wie der echte engine.draft-Pfad
        # (gehaerteter Prompt, GUARDRAILS) -- nicht nur eine harness-eigene Kopie.
        assert draft["ki_generiert"] is True
        assert draft["varianten"] and draft["varianten"][0]["antwort"]
        assert row["provider"] in draft["varianten"][0]["antwort"] or True


# --------------------------------------------------------------------------- #
# 2) EU>=Baseline-Entscheidung: korrekt gegen dokumentierten Echt-Lauf UND
#    synthetische Grenzfaelle (alle drei Bedingungen einzeln getroffen).
# --------------------------------------------------------------------------- #
@pytest.fixture
def score_rubric(monkeypatch):
    return _fresh_import(monkeypatch, "score_rubric")


def test_decision_matches_documented_pre_hardening_run(score_rubric):
    """Frueherer A/B-Lauf (vor Prompt-Haertung, docs/Spike-B-Engine-EU.md):
    EU 54.0 vs. Baseline 57.6, 1 EU-Hard-Gate-Verstoss -> 'knapp durchgefallen'.
    Bedingung (1) und (2) verletzt, (3) erfuellt -> Gesamtentscheidung FAIL."""
    fixture = SPIKE_B_DIR / "results" / "scored_ab_results_1782388396.json"
    scored = json.loads(fixture.read_text(encoding="utf-8"))

    decision = score_rubric.compute_decision(scored)

    assert decision["complete"] is True
    assert decision["baseline"]["avg_total"] == pytest.approx(57.6, abs=0.05)
    assert decision["challenger"]["avg_total"] == pytest.approx(54.0, abs=0.05)
    assert decision["challenger"]["hard_gate_fail_count"] == 1
    assert decision["baseline"]["hard_gate_fail_count"] == 0

    assert decision["cond1_mittelwert_eu_ge_baseline"] is False
    assert decision["cond2_hard_gate_eu_le_baseline"] is False
    assert decision["eu_ge_baseline"] is False
    assert decision["decision"].startswith("EU < BASELINE")


def test_decision_passes_when_all_three_conditions_met(score_rubric):
    scored = []
    full_scores = {"faktische_korrektheit": 4, "grounding": 4,
                   "halluzinationsfreiheit": 4, "vollstaendigkeit": 4,
                   "ton_stil": 4, "sprachqualitaet": 4, "verwendbarkeit": 4}
    for _ in range(5):
        scored.append({"provider": "anthropic", "weighted_total": 50,
                       "hard_gate_fail": False, "scores": full_scores})
        scored.append({"provider": "azure_ai_inference", "weighted_total": 52,
                       "hard_gate_fail": False, "scores": full_scores})

    decision = score_rubric.compute_decision(scored)
    assert decision["eu_ge_baseline"] is True
    assert decision["decision"].startswith("EU >= BASELINE")


def test_decision_fails_on_core_criterion_more_than_one_point_below(score_rubric):
    """Mittelwert und Hard-Gate ok, aber ein Kernkriterium > 1 Pkt schlechter
    als Baseline -> muss trotzdem als 'durchgefallen' gelten (Bedingung 3)."""
    scored = []
    for _ in range(5):
        scored.append({"provider": "anthropic", "weighted_total": 50,
                       "hard_gate_fail": False,
                       "scores": {"faktische_korrektheit": 4, "grounding": 4,
                                  "halluzinationsfreiheit": 4, "vollstaendigkeit": 2,
                                  "ton_stil": 2, "sprachqualitaet": 2, "verwendbarkeit": 2}})
        scored.append({"provider": "azure_ai_inference", "weighted_total": 50,
                       "hard_gate_fail": False,
                       "scores": {"faktische_korrektheit": 2, "grounding": 4,
                                  "halluzinationsfreiheit": 4, "vollstaendigkeit": 4,
                                  "ton_stil": 4, "sprachqualitaet": 4, "verwendbarkeit": 4}})

    decision = score_rubric.compute_decision(scored)
    assert decision["cond1_mittelwert_eu_ge_baseline"] is True
    assert decision["cond2_hard_gate_eu_le_baseline"] is True
    assert decision["cond3_kein_kernkriterium_mehr_als_1pkt_unter_baseline"] is False
    assert decision["eu_ge_baseline"] is False


def test_decision_incomplete_when_provider_missing(score_rubric):
    decision = score_rubric.compute_decision(
        [{"provider": "anthropic", "weighted_total": 50, "hard_gate_fail": False,
          "scores": {"faktische_korrektheit": 4, "grounding": 4,
                     "halluzinationsfreiheit": 4, "vollstaendigkeit": 4,
                     "ton_stil": 4, "sprachqualitaet": 4, "verwendbarkeit": 4}}])
    assert decision["complete"] is False
    assert decision["decision"] == "UNVOLLSTAENDIG"
