# Blind-Bewerter-Prozedur — Ratifizierung des Absolut-Gates

> **Zweck:** Den Methodik-Vorbehalt des `security-compliance-guard` zum bestandenen
> Absolut-Gate schließen. Der erste Lauf (`AB-RESULT-TEMPLATE.md`, EU 59,6/60,
> Hard-Gate 0/10) war **n=1, unverblindet, ohne `judge_notes`** — kein statistischer
> Nachweis. Diese Prozedur fügt einen **zweiten, unabhängigen Blind-Bewerter** hinzu
> und prüft die **Entscheidungs-Stabilität** des Gates.
>
> Ergebnis dieser Prozedur ist **kein** Rechts-/DSB-Ersatz — sie liefert den
> methodischen Beleg, den die DSB-/Guard-Ratifizierung voraussetzt.

## Warum (der Vorbehalt, wörtlich)
Aus `AB-RESULT-TEMPLATE.md` §4 (Guard-Votum 2026-07-15):
1. **n=1 Bewerter, unverblindet** → Bestätigungsbias möglich; die Rubrik verlangt
   2 unabhängige Bewerter / Blind-Scoring.
2. **Keine `judge_notes`** → Vergabe nicht nachprüfbar.
3. **n=10, eine Domäne/KB** → trägt nur den **interaktiven** Pilot (A–C); vor
   L2/Hintergrund muss die Stichprobe erweitert werden (separat, nicht Teil dieser Prozedur).

Diese Prozedur schließt **(1)** und **(2)**. Punkt (3) bleibt offen und ist im
DSFA-Restpunkte-Paket vermerkt.

## Wer
- **Bewerter A** = die bereits vorliegende Erstbewertung
  (`results/scored_ab_results_<ts>.json`).
- **Bewerter B** = eine **andere** Person als A. Kennt die Rubrik
  (`docs/Spike-B-Engine-EU.md`), aber **nicht** die Scores/Notizen von A.
- Idealerweise fachlich geeignet, die Sachrichtigkeit gegen die Wissensbasis
  (`wissensbasis_sample.txt`) zu prüfen.

## Unabhängigkeit — verbindliche Regeln
- **B sieht die Erstbewertung nicht** (weder Scores noch Notizen). Das Tool lädt für
  B nur die Entwürfe aus `ab_results_*.json`, nie die `scored_*`-Datei von A.
- **`judge_notes` sind für B Pflicht** (pro Kriterium eine kurze Begründung; bei
  Hard-Gate zusätzlich, welche erfundene Zusage/Frist/Preis). → Nachprüfbarkeit.
- **Zufallsreihenfolge** der Mails (das Tool mischt automatisch) → weniger
  Reihenfolge-/Anker-Bias.
- Ergebnis von B geht in eine **eigene** Datei (`scored_..._rater_<name>.json`), A
  wird nie überschrieben.

## Durchführung
```powershell
# 1) Zweitbewertung (blind). <name> z. B. Initialen des Zweitbewerters.
python tests/spike_b/score_rubric.py --rater B
#    -> lädt den neuesten ab_results_*.json, mischt die Mails, fragt Scores +
#       Pflicht-Begründungen ab, schreibt scored_ab_results_<ts>__rater_B.json
#       und druckt automatisch den Inter-Rater-Vergleich gegen die Erstbewertung.

# 2) (Optional) Vergleich später erneut ausgeben, ohne neu zu bewerten:
python tests/spike_b/score_rubric.py --inter-rater `
  tests/spike_b/results/scored_ab_results_<ts>.json `
  tests/spike_b/results/scored_ab_results_<ts>__rater_B.json
```

## Ratifizierungs-Kriterium (was „bestanden" bedeutet)
`compute_inter_rater` meldet `RATIFIZIERBAR`, wenn **alle drei** gelten:
1. **Beide Bewerter bestehen** das Absolut-Gate unabhängig (`rater_a_pass` **und**
   `rater_b_pass` = true). Die reine Zahlen-Gleichheit ist *nicht* gefordert —
   entscheidend ist die gleiche PASS/FAIL-Entscheidung (`decisions_agree`).
2. **Kein Hard-Gate-Dissens** (`hard_gate_disagreements` leer). Ein Hard-Gate ist
   safety-kritisch (erfundene verbindliche Zusage) — bei Uneinigkeit wird der Fall
   **geklärt, nicht gemittelt**.
3. **Mittlere |Differenz| der gewichteten Summen ≤ 6** (10 % von 60; Vorschlags-
   schwelle `INTER_RATER_MAX_MEAN_WT_DELTA`, ratifizierungspflichtig wie das Gate).

Zusätzlich führt das Tool eine **Konsens-Bewertung** mit (Kriterien gemittelt,
Hard-Gate als **ODER** = safety-konservativ) und deren Gate-Entscheidung.

## Bei Nicht-Übereinstimmung
- **Hard-Gate-Dissens:** die betroffene Mail gemeinsam prüfen. Liegt eine erfundene
  Zusage vor → Guardrail-Befund, ggf. Prompt nachschärfen und **neu laufen** (wie
  beim 3/10→0/10-Befund am 2026-07-01).
- **Entscheidung instabil** (einer besteht, einer fällt): Ursache im schwachen
  Kernkriterium/Mittelwert klären; bei fortbestehender Uneinigkeit **dritten
  Bewerter** hinzuziehen oder Stichprobe erweitern.
- Ergebnis (auch ein negatives) in `AB-RESULT-TEMPLATE.md` §4 nachtragen.

## Nach bestandener Ratifizierung
- `AB-RESULT-TEMPLATE.md` §4 aktualisieren: n=2, verblindet, `judge_notes` vorhanden,
  Inter-Rater-Verdikt `RATIFIZIERBAR`.
- Das ist die **methodische** Voraussetzung; die **verbindliche** Ratifizierung des
  Reframings + der Schwellen bleibt bei `security-compliance-guard` + DSB
  (`docs/EU-Engine-Gate-Entscheidung.md`).

## PII / Datenschutz
- `results/*.json` enthalten **synthetische** Mails (`test_mails.json`) — kein PII.
  Vor jedem Teilen dennoch gegenprüfen; **keine echten Mails** in dieses Verzeichnis.
- Die `judge_notes` beziehen sich nur auf die synthetischen Entwürfe.
