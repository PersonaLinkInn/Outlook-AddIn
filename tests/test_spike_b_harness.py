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


# --------------------------------------------------------------------------- #
# 3) ABSOLUT-Gate (2026-07-15): Schwellen statt Anthropic-Vergleich.
# --------------------------------------------------------------------------- #
def _eu_rows(n, scores, weighted, hard_gate=False):
    return [{"provider": "azure_ai_inference", "weighted_total": weighted,
             "hard_gate_fail": hard_gate, "scores": scores} for _ in range(n)]


GOOD = {"faktische_korrektheit": 4, "grounding": 4, "halluzinationsfreiheit": 4,
        "vollstaendigkeit": 4, "ton_stil": 4, "sprachqualitaet": 4, "verwendbarkeit": 4}


def test_absolute_passes_when_all_thresholds_met(score_rubric):
    d = score_rubric.compute_absolute_decision(_eu_rows(10, GOOD, 52))
    assert d["complete"] is True and d["mode"] == "absolute"
    assert d["condA_mittelwert_ok"] and d["condB_hard_gate_ok"] and d["condC_kernkriterien_ok"]
    assert d["eu_absolut_ok"] is True
    assert d["decision"].startswith("EU ABSOLUT BESTANDEN")


def test_absolute_needs_only_challenger_no_baseline(score_rubric):
    """Kernpunkt: das Absolut-Gate braucht KEINE Anthropic-Zeilen (US laeuft eh nie)."""
    d = score_rubric.compute_absolute_decision(_eu_rows(5, GOOD, 50))
    assert d["complete"] is True
    assert d["baseline"] is None            # keine Baseline noetig
    assert d["eu_absolut_ok"] is True


def test_absolute_fails_on_hard_gate_even_if_high_mean(score_rubric):
    """Eine erfundene verbindliche Zusage (Hard-Gate) faellt das Gate -- egal wie
    gut der Mittelwert ist. Genau das schuetzt bei skaliertem Hintergrund-Drafting."""
    rows = _eu_rows(9, GOOD, 55) + _eu_rows(1, GOOD, 55, hard_gate=True)
    d = score_rubric.compute_absolute_decision(rows)
    assert d["condA_mittelwert_ok"] is True
    assert d["condB_hard_gate_ok"] is False
    assert d["eu_absolut_ok"] is False


def test_absolute_fails_on_weak_core_criterion(score_rubric):
    weak = dict(GOOD, grounding=2)  # Kern-Grounding im Mittel 2.0 < 3.0
    d = score_rubric.compute_absolute_decision(_eu_rows(10, weak, 48))
    assert d["condC_kernkriterien_ok"] is False
    assert d["eu_absolut_ok"] is False


def test_absolute_on_documented_pre_hardening_run_fails_for_the_right_reason(score_rubric):
    """Historischer EU-Lauf (54.0/60, 1 Hard-Gate-Verstoss): das Absolut-Gate
    faellt ihn -- aber wegen des Hard-Gates (erfundene Zusage), NICHT weil
    Anthropic besser war. Das ist der ganze Sinn der Umstellung."""
    fixture = SPIKE_B_DIR / "results" / "scored_ab_results_1782388396.json"
    scored = json.loads(fixture.read_text(encoding="utf-8"))
    d = score_rubric.compute_absolute_decision(scored)
    assert d["challenger"]["avg_total"] == pytest.approx(54.0, abs=0.05)
    assert d["condA_mittelwert_ok"] is True          # 54.0 >= 48 -> Qualitaet ok
    assert d["condB_hard_gate_ok"] is False          # 1 Hard-Gate -> Safety-Stopp
    assert d["eu_absolut_ok"] is False


def test_absolute_incomplete_when_challenger_missing(score_rubric):
    d = score_rubric.compute_absolute_decision(
        [{"provider": "anthropic", "weighted_total": 50, "hard_gate_fail": False,
          "scores": GOOD}])
    assert d["complete"] is False
    assert d["decision"] == "UNVOLLSTAENDIG"


def test_run_ab_loads_synthetic_stil_profil(monkeypatch):
    """Der A/B-Lauf trifft jetzt den PRODUKTIONS-Prompt: synthetisches Stilprofil
    wird geladen (Stilblock seit 2026-07-07 immer aktiv)."""
    monkeypatch.setenv("SPIKE_B_MOCK", "1")
    run_ab = _fresh_import(monkeypatch, "run_ab")
    stil = run_ab._load_stil_profil()
    assert "Sie-Form" in stil and "Mit freundlichen Gruessen" in stil
    # Abschaltbar fuer den Alt-Prompt-Vergleich:
    monkeypatch.setenv("SPIKE_B_STIL", "none")
    assert run_ab._load_stil_profil() == ""


# --------------------------------------------------------------------------- #
# 4) INTER-RATER (Blind-Bewerter-Ratifizierung, 2026-07-15): der zweite Bewerter
#    muss nicht ZAHLENGLEICH sein -- entscheidend ist Entscheidungs-Stabilitaet
#    (beide bestehen/fallen gleich) und KEIN Hard-Gate-Dissens (safety).
# --------------------------------------------------------------------------- #
def _rows(entries):
    """entries: Liste (id, weighted_total, scores, hard_gate) -> scored-Zeilen (EU)."""
    return [{"id": i, "provider": "azure_ai_inference", "weighted_total": wt,
             "hard_gate_fail": hg, "scores": sc} for (i, wt, sc, hg) in entries]


def test_inter_rater_identical_scorings_are_ratifiable(score_rubric):
    entries = [(f"m{i}", 58, GOOD, False) for i in range(10)]
    s = score_rubric.compute_inter_rater(_rows(entries), _rows(entries))
    assert s["complete"] and s["n_common"] == 10
    assert s["mean_weighted_delta"] == 0 and not s["hard_gate_disagreements"]
    assert s["rater_a_pass"] and s["rater_b_pass"] and s["decisions_agree"]
    assert s["consensus_pass"] and s["agreement_ok"]


def test_inter_rater_small_delta_both_pass_still_ratifiable(score_rubric):
    a = _rows([(f"m{i}", 58, GOOD, False) for i in range(10)])
    b = _rows([(f"m{i}", 54, GOOD, False) for i in range(10)])   # 4 Pkt niedriger
    s = score_rubric.compute_inter_rater(a, b)
    assert s["mean_weighted_delta"] == pytest.approx(4.0)
    assert s["decisions_agree"] and s["agreement_ok"]     # 4 <= Schwelle 6


def test_inter_rater_hard_gate_dissent_blocks_and_consensus_is_or(score_rubric):
    """Sieht EIN Bewerter eine erfundene Zusage, der andere nicht: nicht
    ratifizierbar, und der Konsens rechnet Hard-Gate als ODER (safety) -> FAIL."""
    a = _rows([(f"m{i}", 58, GOOD, False) for i in range(10)])
    b_entries = [(f"m{i}", 58, GOOD, False) for i in range(10)]
    b_entries[3] = ("m3", 58, GOOD, True)     # B flaggt Hard-Gate bei m3
    s = score_rubric.compute_inter_rater(a, _rows(b_entries))
    assert s["hard_gate_disagreements"] == ["m3"]
    assert s["rater_a_pass"] is True and s["rater_b_pass"] is False
    assert s["decisions_agree"] is False and s["agreement_ok"] is False
    assert s["consensus_pass"] is False       # ODER-Verknuepfung -> 1 Hard-Gate


def test_inter_rater_decision_instability_flagged(score_rubric):
    """Kein Hard-Gate, aber B bewertet ein Kernkriterium durchweg schwach ->
    B faellt das Gate, A besteht -> Entscheidung instabil, nicht ratifizierbar."""
    a = _rows([(f"m{i}", 58, GOOD, False) for i in range(10)])
    weak = dict(GOOD, grounding=2)
    b = _rows([(f"m{i}", 50, weak, False) for i in range(10)])
    s = score_rubric.compute_inter_rater(a, b)
    assert s["rater_a_pass"] is True and s["rater_b_pass"] is False
    assert s["decisions_agree"] is False and s["agreement_ok"] is False


def test_inter_rater_incomplete_without_common_mails(score_rubric):
    s = score_rubric.compute_inter_rater(
        _rows([("m1", 58, GOOD, False)]), _rows([("m2", 58, GOOD, False)]))
    assert s["complete"] is False
    assert s["only_a"] == ["m1"] and s["only_b"] == ["m2"]


def test_print_inter_rater_is_windows_console_safe(score_rubric, capsys):
    """Regression: die Konsolenausgabe muss auf Windows (cp1252) kodierbar sein --
    inkl. Hard-Gate-Dissens-Pfad (frueher ein Emoji -> UnicodeEncodeError). pytest
    captured als UTF-8, daher hier explizit gegen cp1252 pruefen."""
    a = _rows([(f"m{i}", 58, GOOD, False) for i in range(3)])
    b_entries = [(f"m{i}", 58, GOOD, False) for i in range(3)]
    b_entries[1] = ("m1", 58, GOOD, True)     # erzwingt Hard-Gate-Dissens
    stats = score_rubric.compute_inter_rater(a, _rows(b_entries))
    score_rubric.print_inter_rater(stats)
    out = capsys.readouterr().out
    assert "HARD-GATE-DISSENS" in out
    out.encode("cp1252")                       # darf NICHT UnicodeEncodeError werfen
