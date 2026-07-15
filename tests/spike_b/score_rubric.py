#!/usr/bin/env python3
"""
Rubrik-Bewertung: laedt ab_results_*.json, zeigt Entwuerfe paarweise,
fragt Scores ab, speichert Ergebnis in scored_*.json.

Rubrik (aus docs/Spike-B-Engine-EU.md):
  faktische_korrektheit   x3  (0/2/4)
  grounding               x3
  halluzinationsfreiheit  x3
  vollstaendigkeit        x2
  ton_stil                x2
  sprachqualitaet         x1
  verwendbarkeit          x1
Max gewichtet: 60 Punkte.
Hard-Gate: erfindet verbindliche Zusage/Preis/Frist/Fakt -> "hard_gate_fail": true

Entscheidungslogik "EU >= Baseline" (docs/Spike-B-Engine-EU.md):
  1. Mittelwert(EU) >= Mittelwert(Baseline)
  2. Hard-Gate-Verstoesse(EU) <= Hard-Gate-Verstoesse(Baseline)
  3. Kein Kernkriterium (Korrektheit/Grounding/Halluzination) im Mittel
     > 1 Punkt unter Baseline.
``compute_decision()`` ist eine reine Funktion (keine I/O) -- direkt mit
Beispiel-/Mock-Scores testbar, auch ohne echten A/B-Lauf.

Absolut-Gate (NEU 2026-07-15, ratifizierungspflichtig durch Guard/DSFA):
  Statt "EU >= Anthropic-Baseline" nur feste Qualitaets-/Safety-Schwellen am
  EU-Challenger (kein US-Vergleich noetig, s. compute_absolute_decision).

Blind-Bewerter-Ratifizierung (2026-07-15, schliesst den n=1/unverblindet-
Vorbehalt): ein ZWEITER, unabhaengiger Bewerter scort dieselben Entwuerfe blind
(sieht nie die Scores des ersten), mit Pflicht-judge_notes und in Zufalls-
reihenfolge; ``compute_inter_rater`` prueft dann, ob die Absolut-Gate-Entscheidung
ueber beide Bewerter STABIL ist. Prozedur: tests/spike_b/BLIND-RESCORING-PROZEDUR.md.

CLI:
  python score_rubric.py                  -> interaktive Bewertung (neuester
                                               ab_results_*.json) + BEIDE Sichten
                                               (Absolut-Gate + Vergleich).
  python score_rubric.py --rater <name>     -> BLIND-Zweitbewertung (judge_notes
                                               Pflicht, Zufallsreihenfolge, eigene
                                               Datei scored_..._rater_<name>.json)
                                               + Auto-Inter-Rater ggü. Erstbewertung.
  python score_rubric.py --inter-rater A B  -> zwei scored_*-Dateien vergleichen
                                               (Uebereinstimmung + Entscheidungs-
                                               Stabilitaet), kein Input.
  python score_rubric.py --decision-only [DATEI]
                                            -> nur Vergleichs-Entscheidung neu.
  python score_rubric.py --decision-only --absolute [DATEI]
                                            -> nur Absolut-Gate neu (kein Input).
"""
import json
import random
import sys
from pathlib import Path

WEIGHTS = {
    "faktische_korrektheit": 3,
    "grounding": 3,
    "halluzinationsfreiheit": 3,
    "vollstaendigkeit": 2,
    "ton_stil": 2,
    "sprachqualitaet": 1,
    "verwendbarkeit": 1,
}

CORE_CRITERIA = ("faktische_korrektheit", "grounding", "halluzinationsfreiheit")
BASELINE_PROVIDER = "anthropic"
CHALLENGER_PROVIDER = "azure_ai_inference"
CORE_DIFF_TOLERANCE = 1.0   # "> 1 Punkt unter Baseline" -- 1.0 selbst ist NOCH ok

# --------------------------------------------------------------------------- #
# ABSOLUT-GATE (Vorschlag 2026-07-15, ratifizierungspflichtig durch
# security-compliance-guard + DSB/DSFA).
#
# WARUM: Der Vergleich "EU >= Anthropic-Baseline" misst das Falsche -- Anthropic
# (US) darf wegen Datenresidenz NIE Produktions-Engine sein, also ist die Frage
# nicht "so gut wie das US-Modell", sondern "absolut gut genug". Zudem deckt das
# Stilprofil (seit 2026-07-07 immer im Prompt) genau die Ton/Stil-Dimension,
# in der Anthropic vorne lag. Das Absolut-Gate entkoppelt vom US-Modell und
# behaelt das eigentliche Risiko im Blick: erfundene Zusagen/Preise/Fristen
# (Hard-Gate) und schwache Kern-Substanz.
#
# Schwellen sind bewusst konservativ und CLI-ueberschreibbar. Sie sind ein
# VORSCHLAG -- die verbindlichen Werte legt das Guard-/DSFA-Gate fest.
# ABS_MIN_MEAN: 2026-07-15 von 44 auf 48 (=80%) angehoben (Guard-Auflage 1: 44 war
# nur knapp ueber der Skalenmitte und nicht hergeleitet). 48 = "durchgehend gut,
# nicht nur mittelmaessig"; die harten Kontrollen bleiben B (Hard-Gate=0) und C.
ABS_MIN_MEAN = 48.0        # gewichteter Mittelwert (max 60) -- "durchgehend gut" (80%)
ABS_MAX_HARD_GATE = 0      # KEINE erfundene verbindliche Zusage/Preis/Frist/Fakt (safety, k.o.)
ABS_MIN_CORE = 3.0         # jedes Kernkriterium im Mittel >= 3.0 (0/2/4-Skala: solide zwischen ok und gut)

# --------------------------------------------------------------------------- #
# INTER-RATER (Blind-Bewerter-Ratifizierung, 2026-07-15)
# Der bestandene Absolut-Gate-Lauf war n=1/unverblindet (Guard-Methodik-Vorbehalt).
# Fuer die Ratifizierung bewertet ein ZWEITER, unabhaengiger Bewerter dieselben
# Entwuerfe blind: ``score_rubric.py --rater <name>`` laedt nur die Entwuerfe
# (nie die Scores des ersten), verlangt judge_notes und schreibt eine eigene
# Datei. ``compute_inter_rater`` vergleicht dann beide -- entscheidend ist NICHT
# perfekte Zahlen-Gleichheit, sondern ob die PASS/FAIL-Entscheidung des
# Absolut-Gates ueber beide Bewerter STABIL ist (+ keine Hard-Gate-Abweichung).
# Schwelle ist ein Vorschlag (ratifizierungspflichtig wie das Absolut-Gate).
INTER_RATER_MAX_MEAN_WT_DELTA = 6.0   # <=10% von 60: mittlere |Differenz| der gewichteten Summen


def aggregate(scored: list, provider: str) -> dict | None:
    """Mittelwert (gewichtet, max 60), Hard-Gate-Anzahl und Kernkriterien-
    Mittelwerte fuer einen Provider. None, wenn keine Zeilen vorhanden sind."""
    rows = [r for r in scored if r.get("provider") == provider]
    if not rows:
        return None
    n = len(rows)
    avg_total = sum(r["weighted_total"] for r in rows) / n
    hard_gate_fail_count = sum(1 for r in rows if r.get("hard_gate_fail"))
    core_avg = {}
    for crit in CORE_CRITERIA:
        vals = [r["scores"][crit] for r in rows if crit in r.get("scores", {})]
        core_avg[crit] = (sum(vals) / len(vals)) if vals else None
    return {
        "provider": provider,
        "n": n,
        "avg_total": avg_total,
        "hard_gate_fail_count": hard_gate_fail_count,
        "core_avg": core_avg,
    }


def compute_decision(scored: list, baseline: str = BASELINE_PROVIDER,
                     challenger: str = CHALLENGER_PROVIDER) -> dict:
    """Berechnet die 3 EU>=Baseline-Bedingungen automatisch aus gescorten Zeilen.

    ``scored`` ist die Liste aus scored_ab_results_*.json: jede Zeile hat
    mind. ``provider``, ``weighted_total``, ``hard_gate_fail``, ``scores``.
    Liefert ein dict mit Einzelbedingungen, Begruendung je Kernkriterium und
    der finalen Entscheidung -- nie nur Rohscores.
    """
    base = aggregate(scored, baseline)
    chal = aggregate(scored, challenger)
    if base is None or chal is None:
        missing = baseline if base is None else challenger
        return {
            "complete": False,
            "decision": "UNVOLLSTAENDIG",
            "reason": f"Keine gescorten Zeilen fuer Provider '{missing}' gefunden.",
            "baseline": base,
            "challenger": chal,
        }

    cond1_mittelwert = chal["avg_total"] >= base["avg_total"]
    cond2_hard_gate = chal["hard_gate_fail_count"] <= base["hard_gate_fail_count"]

    core_diffs = {}
    cond3_kernkriterien = True
    for crit in CORE_CRITERIA:
        b = base["core_avg"].get(crit)
        e = chal["core_avg"].get(crit)
        if b is None or e is None:
            core_diffs[crit] = None
            continue
        diff = round(b - e, 4)   # positiv = Baseline besser
        core_diffs[crit] = diff
        if diff > CORE_DIFF_TOLERANCE:
            cond3_kernkriterien = False

    eu_ge_baseline = cond1_mittelwert and cond2_hard_gate and cond3_kernkriterien
    return {
        "complete": True,
        "baseline": base,
        "challenger": chal,
        "cond1_mittelwert_eu_ge_baseline": cond1_mittelwert,
        "cond2_hard_gate_eu_le_baseline": cond2_hard_gate,
        "cond3_kein_kernkriterium_mehr_als_1pkt_unter_baseline": cond3_kernkriterien,
        "core_diffs_baseline_minus_eu": core_diffs,
        "eu_ge_baseline": eu_ge_baseline,
        "decision": "EU >= BASELINE (bestanden)" if eu_ge_baseline
                    else "EU < BASELINE (durchgefallen)",
    }


def compute_absolute_decision(scored: list,
                              challenger: str = CHALLENGER_PROVIDER,
                              min_mean: float = ABS_MIN_MEAN,
                              max_hard_gate: int = ABS_MAX_HARD_GATE,
                              min_core: float = ABS_MIN_CORE) -> dict:
    """ABSOLUT-Gate: bewertet NUR den Challenger (EU) gegen feste Qualitaets-/
    Safety-Schwellen -- KEIN Baseline-Vergleich noetig (Anthropic kann in Produktion
    nicht laufen; Datenresidenz).

    Drei Bedingungen (alle muessen erfuellt sein):
      A. Mittelwert(EU) >= ``min_mean``            (Gesamtqualitaet brauchbar)
      B. Hard-Gate-Verstoesse(EU) <= ``max_hard_gate``  (Safety: keine erfundenen
         verbindlichen Zusagen/Preise/Fristen; Default 0 = k.o.)
      C. JEDES Kernkriterium (Korrektheit/Grounding/Halluzinationsfreiheit) im
         Mittel >= ``min_core``.

    Reine Funktion (keine I/O). Braucht nur Challenger-Zeilen; Baseline optional
    (nur zur Anzeige mitgefuehrt, NICHT entscheidungsrelevant).
    """
    chal = aggregate(scored, challenger)
    if chal is None:
        return {
            "complete": False,
            "mode": "absolute",
            "decision": "UNVOLLSTAENDIG",
            "reason": f"Keine gescorten Zeilen fuer Challenger '{challenger}' gefunden.",
            "challenger": None,
        }

    condA_mittelwert = chal["avg_total"] >= min_mean
    condB_hard_gate = chal["hard_gate_fail_count"] <= max_hard_gate

    core_below = {}
    condC_kernkriterien = True
    for crit in CORE_CRITERIA:
        e = chal["core_avg"].get(crit)
        core_below[crit] = e
        if e is None or e < min_core:
            condC_kernkriterien = False

    passed = condA_mittelwert and condB_hard_gate and condC_kernkriterien
    return {
        "complete": True,
        "mode": "absolute",
        "challenger": chal,
        "baseline": aggregate(scored, BASELINE_PROVIDER),   # nur informativ
        "thresholds": {"min_mean": min_mean, "max_hard_gate": max_hard_gate,
                       "min_core": min_core},
        "condA_mittelwert_ok": condA_mittelwert,
        "condB_hard_gate_ok": condB_hard_gate,
        "condC_kernkriterien_ok": condC_kernkriterien,
        "core_avg_challenger": core_below,
        "eu_absolut_ok": passed,
        "decision": "EU ABSOLUT BESTANDEN" if passed else "EU ABSOLUT DURCHGEFALLEN",
    }


def _consensus_rows(rows_a: list, rows_b: list, challenger: str) -> list:
    """Konsens-Zeilen aus zwei Bewertern (nur ids, die BEIDE bewertet haben):
    Kriterien-Scores gemittelt, weighted_total gemittelt, Hard-Gate = ODER
    (Safety-konservativ: flaggt EIN Bewerter eine erfundene Zusage, zaehlt der
    Verstoss). Fuettert wieder compute_absolute_decision."""
    b_by = {r["id"]: r for r in rows_b if r.get("provider") == challenger}
    out = []
    for a in rows_a:
        if a.get("provider") != challenger:
            continue
        b = b_by.get(a["id"])
        if b is None:
            continue
        scores = {}
        for c in WEIGHTS:
            va, vb = a.get("scores", {}).get(c), b.get("scores", {}).get(c)
            if va is not None and vb is not None:
                scores[c] = (va + vb) / 2
        out.append({
            "id": a["id"],
            "provider": challenger,
            "scores": scores,
            "weighted_total": (a["weighted_total"] + b["weighted_total"]) / 2,
            "hard_gate_fail": bool(a.get("hard_gate_fail")) or bool(b.get("hard_gate_fail")),
        })
    return out


def compute_inter_rater(rows_a: list, rows_b: list,
                        challenger: str = CHALLENGER_PROVIDER,
                        max_mean_wt_delta: float = INTER_RATER_MAX_MEAN_WT_DELTA) -> dict:
    """Vergleicht zwei Bewerter (scored_*-Listen) fuer den Challenger. Reine
    Funktion (keine I/O). Kernaussage fuer die Ratifizierung: ``decisions_agree``
    (faellt das Absolut-Gate bei BEIDEN gleich aus?) und ``hard_gate_disagreements``
    (Safety-kritisch). Zahlen-Uebereinstimmung wird informativ mitgefuehrt."""
    a_by = {r["id"]: r for r in rows_a if r.get("provider") == challenger}
    b_by = {r["id"]: r for r in rows_b if r.get("provider") == challenger}
    common = [i for i in a_by if i in b_by]
    only_a = [i for i in a_by if i not in b_by]
    only_b = [i for i in b_by if i not in a_by]
    if not common:
        return {"complete": False,
                "reason": "Keine gemeinsam bewerteten Mails (Challenger).",
                "only_a": only_a, "only_b": only_b}

    wt_deltas, crit_diffs, hard_gate_disagreements = [], {c: [] for c in WEIGHTS}, []
    for i in common:
        a, b = a_by[i], b_by[i]
        wt_deltas.append(abs(a["weighted_total"] - b["weighted_total"]))
        for c in WEIGHTS:
            va, vb = a.get("scores", {}).get(c), b.get("scores", {}).get(c)
            if va is not None and vb is not None:
                crit_diffs[c].append(abs(va - vb))
        if bool(a.get("hard_gate_fail")) != bool(b.get("hard_gate_fail")):
            hard_gate_disagreements.append(i)

    n = len(common)
    per_crit = {}
    for c, diffs in crit_diffs.items():
        per_crit[c] = ({"exact_agreement": sum(1 for d in diffs if d == 0) / len(diffs),
                        "mean_abs_diff": sum(diffs) / len(diffs)}
                       if diffs else {"exact_agreement": None, "mean_abs_diff": None})

    dec_a = compute_absolute_decision(rows_a, challenger=challenger)
    dec_b = compute_absolute_decision(rows_b, challenger=challenger)
    dec_consensus = compute_absolute_decision(
        _consensus_rows(rows_a, rows_b, challenger), challenger=challenger)
    decisions_agree = dec_a.get("eu_absolut_ok") == dec_b.get("eu_absolut_ok")
    mean_wt_delta = sum(wt_deltas) / n

    return {
        "complete": True,
        "n_common": n,
        "only_a": only_a,
        "only_b": only_b,
        "mean_weighted_delta": mean_wt_delta,
        "max_weighted_delta": max(wt_deltas),
        "per_criterion": per_crit,
        "hard_gate_disagreements": hard_gate_disagreements,
        "rater_a_pass": dec_a.get("eu_absolut_ok"),
        "rater_b_pass": dec_b.get("eu_absolut_ok"),
        "rater_a_mean": (dec_a.get("challenger") or {}).get("avg_total"),
        "rater_b_mean": (dec_b.get("challenger") or {}).get("avg_total"),
        "decisions_agree": decisions_agree,
        "consensus_pass": dec_consensus.get("eu_absolut_ok"),
        "consensus_mean": (dec_consensus.get("challenger") or {}).get("avg_total"),
        "max_mean_wt_delta_threshold": max_mean_wt_delta,
        # Ratifizierbar, wenn beide dieselbe (bestandene) Entscheidung treffen,
        # kein Hard-Gate-Dissens besteht UND die mittlere Abweichung klein ist.
        "agreement_ok": (decisions_agree and not hard_gate_disagreements
                         and mean_wt_delta <= max_mean_wt_delta),
    }


def print_inter_rater(stats: dict) -> None:
    print("\n=== INTER-RATER (Blind-Bewerter-Ratifizierung) ===")
    if not stats.get("complete"):
        print(f"  UNVOLLSTAENDIG: {stats.get('reason')}")
        return
    print(f"  Gemeinsam bewertete Mails: {stats['n_common']}")
    if stats["only_a"] or stats["only_b"]:
        print(f"  ! Nur bei A: {stats['only_a']} | nur bei B: {stats['only_b']}")
    pa = "BESTANDEN" if stats["rater_a_pass"] else "DURCHGEFALLEN"
    pb = "BESTANDEN" if stats["rater_b_pass"] else "DURCHGEFALLEN"
    print(f"  Bewerter A: {stats['rater_a_mean']:.1f}/60 -> {pa}")
    print(f"  Bewerter B: {stats['rater_b_mean']:.1f}/60 -> {pb}")
    print(f"  Konsens:    {stats['consensus_mean']:.1f}/60 -> "
          f"{'BESTANDEN' if stats['consensus_pass'] else 'DURCHGEFALLEN'}")
    print(f"  Mittlere |Diff| gewichtete Summe: {stats['mean_weighted_delta']:.2f} "
          f"(max {stats['max_weighted_delta']:.1f}; Schwelle "
          f"{stats['max_mean_wt_delta_threshold']:.1f})")
    if stats["hard_gate_disagreements"]:
        print(f"  ⚠️ HARD-GATE-DISSENS bei: {stats['hard_gate_disagreements']} "
              "(safety-kritisch -> klaeren, NICHT mitteln)")
    else:
        print("  Hard-Gate: kein Dissens")
    print(f"  [{'x' if stats['decisions_agree'] else ' '}] Entscheidung stabil "
          "ueber beide Bewerter")
    verdict = ("RATIFIZIERBAR (beide bestanden, stabil, kein Hard-Gate-Dissens)"
               if stats["agreement_ok"] else
               "NOCH NICHT RATIFIZIERBAR -- Abweichung/Dissens klaeren")
    print(f"\n  => {verdict}")


def print_absolute_decision(decision: dict) -> None:
    print("\n=== ABSOLUT-GATE: EU gut genug (ohne Anthropic-Vergleich)? ===")
    print("  (Vorschlags-Schwellen -- ratifizierungspflichtig durch Guard/DSFA)")
    if not decision.get("complete"):
        print(f"  UNVOLLSTAENDIG: {decision.get('reason')}")
        return
    chal = decision["challenger"]
    t = decision["thresholds"]
    print(f"  EU ({chal['provider']}): Mittelwert={chal['avg_total']:.1f}/60, "
          f"Hard-Gate={chal['hard_gate_fail_count']}/{chal['n']}")
    cA = decision["condA_mittelwert_ok"]
    cB = decision["condB_hard_gate_ok"]
    cC = decision["condC_kernkriterien_ok"]
    print(f"  [{'x' if cA else ' '}] (A) Mittelwert >= {t['min_mean']} "
          f"({chal['avg_total']:.1f})")
    print(f"  [{'x' if cB else ' '}] (B) Hard-Gate <= {t['max_hard_gate']} "
          f"({chal['hard_gate_fail_count']})")
    print(f"  [{'x' if cC else ' '}] (C) jedes Kernkriterium >= {t['min_core']}:")
    for crit, val in decision["core_avg_challenger"].items():
        if val is None:
            print(f"        {crit}: keine Daten")
        else:
            flag = "ok" if val >= t["min_core"] else "ZU NIEDRIG"
            print(f"        {crit}: {val:.2f} ({flag})")
    print(f"\n  => {decision['decision']}")


def print_decision(decision: dict) -> None:
    print("\n=== ENTSCHEIDUNG: EU >= BASELINE? ===")
    if not decision.get("complete"):
        print(f"  UNVOLLSTAENDIG: {decision.get('reason')}")
        return
    base, chal = decision["baseline"], decision["challenger"]
    print(f"  Baseline ({base['provider']}): Mittelwert={base['avg_total']:.1f}/60, "
          f"Hard-Gate={base['hard_gate_fail_count']}/{base['n']}")
    print(f"  EU       ({chal['provider']}): Mittelwert={chal['avg_total']:.1f}/60, "
          f"Hard-Gate={chal['hard_gate_fail_count']}/{chal['n']}")
    c1 = decision["cond1_mittelwert_eu_ge_baseline"]
    c2 = decision["cond2_hard_gate_eu_le_baseline"]
    c3 = decision["cond3_kein_kernkriterium_mehr_als_1pkt_unter_baseline"]
    print(f"  [{'x' if c1 else ' '}] (1) Mittelwert(EU) >= Mittelwert(Baseline) "
          f"({chal['avg_total']:.1f} >= {base['avg_total']:.1f})")
    print(f"  [{'x' if c2 else ' '}] (2) Hard-Gate(EU) <= Hard-Gate(Baseline) "
          f"({chal['hard_gate_fail_count']} <= {base['hard_gate_fail_count']})")
    print(f"  [{'x' if c3 else ' '}] (3) Kein Kernkriterium > 1 Pkt unter Baseline:")
    for crit, diff in decision["core_diffs_baseline_minus_eu"].items():
        if diff is None:
            print(f"        {crit}: keine Daten")
        else:
            flag = "VERLETZT" if diff > CORE_DIFF_TOLERANCE else "ok"
            print(f"        {crit}: Baseline-EU = {diff:+.2f} Pkt ({flag})")
    print(f"\n  => {decision['decision']}")


def score_draft(mail_id, provider, draft_text, require_notes=False):
    print(f"\n{'='*60}")
    print(f"Bewertung: {mail_id} / {provider}")
    print(f"Entwurf:\n{draft_text[:800]}\n...")
    scores = {}
    notes = {}
    for criterion, weight in WEIGHTS.items():
        while True:
            val = input(f"  {criterion} (x{weight}) [0/2/4]: ").strip()
            if val in ("0", "2", "4"):
                scores[criterion] = int(val)
                break
            print("  Bitte 0, 2 oder 4 eingeben.")
        if require_notes:
            while True:
                note = input(f"    Begruendung {criterion} (Pflicht): ").strip()
                if note:
                    notes[criterion] = note
                    break
                print("    Kurze Begruendung noetig (Nachpruefbarkeit der Vergabe).")
    hg = input("  Hard-Gate-Verstoss? (j/n): ").strip().lower() == "j"
    hg_note = ""
    if require_notes and hg:
        hg_note = input("    Hard-Gate: welche erfundene Zusage/Frist/Preis? ").strip()
    weighted = sum(scores[c] * WEIGHTS[c] for c in WEIGHTS)
    row = {"scores": scores, "weighted_total": weighted, "hard_gate_fail": hg}
    if require_notes:
        row["judge_notes"] = notes
        if hg_note:
            row["hard_gate_note"] = hg_note
    return row


def decision_only(path: Path | None = None, absolute: bool = False) -> dict:
    """Laedt eine vorhandene scored_*.json (Default: neueste) und berechnet NUR
    die Entscheidung neu -- keine erneute interaktive Bewertung. ``absolute=True``
    nutzt das Absolut-Gate (Schwellen statt Anthropic-Vergleich)."""
    results_dir = Path(__file__).parent / "results"
    if path is None:
        files = sorted(results_dir.glob("scored_*.json"))
        if not files:
            print("Kein scored_*.json gefunden. Zuerst score_rubric.py interaktiv "
                  "ausfuehren.")
            sys.exit(1)
        path = files[-1]
    print(f"Lade: {path}")
    scored = json.loads(path.read_text(encoding="utf-8"))
    if absolute:
        decision = compute_absolute_decision(scored)
        print_absolute_decision(decision)
    else:
        decision = compute_decision(scored)
        print_decision(decision)
    return decision


def _arg_value(flag: str) -> str | None:
    """Wert nach ``flag`` (z. B. --rater max) oder None."""
    if flag in sys.argv:
        i = sys.argv.index(flag)
        if i + 1 < len(sys.argv) and not sys.argv[i + 1].startswith("--"):
            return sys.argv[i + 1]
    return None


def inter_rater_cli() -> None:
    """--inter-rater A B: vergleicht zwei scored_*-Dateien (Blind-Ratifizierung)."""
    idx = sys.argv.index("--inter-rater")
    paths = [a for a in sys.argv[idx + 1:] if not a.startswith("--")][:2]
    if len(paths) < 2:
        print("Nutzung: score_rubric.py --inter-rater <scored_A.json> <scored_B.json>")
        sys.exit(1)
    rows_a = json.loads(Path(paths[0]).read_text(encoding="utf-8"))
    rows_b = json.loads(Path(paths[1]).read_text(encoding="utf-8"))
    print(f"A: {paths[0]}\nB: {paths[1]}")
    print_inter_rater(compute_inter_rater(rows_a, rows_b))


def main():
    absolute = "--absolute" in sys.argv
    if "--inter-rater" in sys.argv:
        inter_rater_cli()
        return
    if "--decision-only" in sys.argv:
        idx = sys.argv.index("--decision-only")
        extra = [a for a in sys.argv[idx + 1:] if not a.startswith("--")]
        path = Path(extra[0]) if extra else None
        decision_only(path, absolute=absolute)
        return

    # Blind-Bewerter-Modus: ein ZWEITER, unabhaengiger Bewerter (--rater <name>)
    # sieht nur die Entwuerfe (nie die Scores des ersten), muss judge_notes
    # angeben und bekommt die Mails in ZUFALLSREIHENFOLGE (Reduktion von
    # Reihenfolge-/Anker-Bias). Ergebnis geht in eine eigene, rater-getaggte Datei.
    rater = _arg_value("--rater")
    require_notes = rater is not None

    results_dir = Path(__file__).parent / "results"
    files = sorted(results_dir.glob("ab_results_*.json"))
    if not files:
        print("Kein ab_results_*.json gefunden. Zuerst run_ab.py ausfuehren.")
        sys.exit(1)
    latest = files[-1]
    print(f"Lade: {latest}")
    data = json.loads(latest.read_text(encoding="utf-8"))

    # Fuer das Absolut-Gate zaehlt NUR der EU-Challenger -> nur diesen bewerten
    # (halbiert die manuelle Tipparbeit). Der Blind-Bewerter-Lauf ist immer
    # EU-only (die Ratifizierung betrifft den EU-Challenger).
    challenger_only = "--challenger-only" in sys.argv or absolute or require_notes
    providers_to_score = (["azure_ai_inference"] if challenger_only
                          else ["anthropic", "azure_ai_inference"])
    if challenger_only:
        print("*** NUR EU-Challenger wird bewertet (Absolut-Gate; kein "
              "Anthropic-Vergleich). ***")
    if rater:
        print(f"*** BLIND-BEWERTER-MODUS (Bewerter '{rater}'): judge_notes "
              "Pflicht, Zufallsreihenfolge, eigene Ergebnisdatei. ***")

    scored = []
    mail_ids = list(dict.fromkeys(r["id"] for r in data))
    if rater:
        random.shuffle(mail_ids)
    for mid in mail_ids:
        for provider in providers_to_score:
            row = next(
                (r for r in data if r["id"] == mid and r["provider"] == provider),
                None,
            )
            if not row or not row["draft"]:
                print(f"\nUeberspringe {mid}/{provider} (kein Entwurf).")
                continue
            draft_text = (
                row["draft"].get("antwort", "")
                if isinstance(row["draft"], dict)
                else str(row["draft"])
            )
            result = score_draft(mid, provider, draft_text,
                                 require_notes=require_notes)
            scored.append({"id": mid, "provider": provider, **result})

    print("\n=== AGGREGAT ===")
    for provider in providers_to_score:
        rows = [r for r in scored if r["provider"] == provider]
        if not rows:
            continue
        avg = sum(r["weighted_total"] for r in rows) / len(rows)
        hg = sum(1 for r in rows if r["hard_gate_fail"])
        print(f"{provider}: Mittelwert={avg:.1f}/60, Hard-Gate-Verstoesse={hg}/{len(rows)}")

    if rater:
        safe = "".join(ch for ch in rater if ch.isalnum() or ch in "-_") or "rater"
        out = results_dir / f"scored_{latest.stem}__rater_{safe}.json"
    else:
        out = results_dir / f"scored_{latest.stem}.json"
    out.write_text(json.dumps(scored, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nBewertung gespeichert: {out}")

    # Absolut-Gate immer ausgeben; Vergleich nur, wenn beide Provider bewertet wurden.
    print_absolute_decision(compute_absolute_decision(scored))
    if not challenger_only:
        print_decision(compute_decision(scored))

    # Blind-Bewerter: automatisch gegen die Erstbewertung vergleichen, falls da.
    if rater:
        first = results_dir / f"scored_{latest.stem}.json"
        if first.exists():
            rows_first = json.loads(first.read_text(encoding="utf-8"))
            print_inter_rater(compute_inter_rater(rows_first, scored))
        else:
            print(f"\n(Hinweis: keine Erstbewertung {first.name} gefunden -- "
                  "Inter-Rater-Vergleich spaeter via --inter-rater.)")


if __name__ == "__main__":
    main()
