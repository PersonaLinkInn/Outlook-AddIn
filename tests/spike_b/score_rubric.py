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

CLI:
  python score_rubric.py                  -> interaktive Bewertung (neuester
                                               ab_results_*.json) + Entscheidung
  python score_rubric.py --decision-only [DATEI]
                                            -> nur Entscheidung aus einer
                                               bereits vorhandenen scored_*.json
                                               neu berechnen (kein Input noetig).
"""
import json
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


def score_draft(mail_id, provider, draft_text):
    print(f"\n{'='*60}")
    print(f"Bewertung: {mail_id} / {provider}")
    print(f"Entwurf:\n{draft_text[:800]}\n...")
    scores = {}
    for criterion, weight in WEIGHTS.items():
        while True:
            val = input(f"  {criterion} (x{weight}) [0/2/4]: ").strip()
            if val in ("0", "2", "4"):
                scores[criterion] = int(val)
                break
            print("  Bitte 0, 2 oder 4 eingeben.")
    hg = input("  Hard-Gate-Verstoss? (j/n): ").strip().lower() == "j"
    weighted = sum(scores[c] * WEIGHTS[c] for c in WEIGHTS)
    return {"scores": scores, "weighted_total": weighted, "hard_gate_fail": hg}


def decision_only(path: Path | None = None) -> dict:
    """Laedt eine vorhandene scored_*.json (Default: neueste) und berechnet NUR
    die EU>=Baseline-Entscheidung neu -- keine erneute interaktive Bewertung.
    Nuetzlich, um die Logik gegen einen frueheren Lauf zu pruefen oder die
    Entscheidung nach manueller Korrektur einer scored-Datei neu zu ziehen."""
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
    decision = compute_decision(scored)
    print_decision(decision)
    return decision


def main():
    if "--decision-only" in sys.argv:
        idx = sys.argv.index("--decision-only")
        extra = sys.argv[idx + 1:]
        path = Path(extra[0]) if extra else None
        decision_only(path)
        return

    results_dir = Path(__file__).parent / "results"
    files = sorted(results_dir.glob("ab_results_*.json"))
    if not files:
        print("Kein ab_results_*.json gefunden. Zuerst run_ab.py ausfuehren.")
        sys.exit(1)
    latest = files[-1]
    print(f"Lade: {latest}")
    data = json.loads(latest.read_text(encoding="utf-8"))

    scored = []
    mail_ids = list(dict.fromkeys(r["id"] for r in data))
    for mid in mail_ids:
        for provider in ["anthropic", "azure_ai_inference"]:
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
            result = score_draft(mid, provider, draft_text)
            scored.append({"id": mid, "provider": provider, **result})

    print("\n=== AGGREGAT ===")
    for provider in ["anthropic", "azure_ai_inference"]:
        rows = [r for r in scored if r["provider"] == provider]
        if not rows:
            continue
        avg = sum(r["weighted_total"] for r in rows) / len(rows)
        hg = sum(1 for r in rows if r["hard_gate_fail"])
        print(f"{provider}: Mittelwert={avg:.1f}/60, Hard-Gate-Verstoesse={hg}/{len(rows)}")

    out = results_dir / f"scored_{latest.stem}.json"
    out.write_text(json.dumps(scored, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nBewertung gespeichert: {out}")

    print_decision(compute_decision(scored))


if __name__ == "__main__":
    main()
