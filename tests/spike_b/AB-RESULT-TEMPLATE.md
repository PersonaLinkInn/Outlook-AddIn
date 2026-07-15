# Spike-B A/B-Ergebnis: EU (Mistral-Large-3) — Absolut-Gate, gehärteter Prompt

> **Status: AUSGEFÜLLT (2026-07-15) — EU ABSOLUT BESTANDEN.** Bewertet mit dem
> **Absolut-Gate** (Schwellen statt Anthropic-Vergleich, `score_rubric.py --absolute`,
> s. `docs/EU-Engine-Gate-Entscheidung.md` Nachtrag). EU-only-Lauf (`--challenger-only`).
> **Reframing + Schwellen sind ratifizierungspflichtig durch `security-compliance-guard` + DSB/DSFA;**
> bis dahin bleibt die „nur synthetische Mails"-Sperre bestehen.
>
> Rubrik/Gewichte: `docs/Spike-B-Engine-EU.md`. Absolut-Gate: `score_rubric.compute_absolute_decision`.

## 1. Lauf-Metadaten

| Feld | Wert |
|---|---|
| Datum | 2026-07-15 |
| Prompt-Version | gehärtet, `engine/draft.py`, `GUARDRAILS` = **VIER Regeln** (2026-07-15: Regel 1 „keine Zeitangabe ausserhalb der KB, Kundendauer nicht bestätigen" + Regel 3 „keine festeren Zusagen als die KB / Hedging verbatim" — nach Hard-Gate-Befund 3/10 am 2026-07-01-Lauf). Zusätzlich immer der Stilblock (`_stil_block`). |
| Baseline-Modell | — (nicht gefahren; EU-only via `--challenger-only`, kein US-Vergleich nötig) |
| EU-Modell | Mistral-Large-3 (Azure AI Foundry, DataZone, Germany West Central) |
| Anzahl Mails | 10 (synthetisch, `test_mails.json`) |
| `ab_results_*.json` | `tests/spike_b/results/ab_results_1784119571.json` |
| `scored_*.json` | `tests/spike_b/results/scored_ab_results_1784119571.json` |
| Bewerter | User — **1 Bewerter (n=1), unverblindet** ⚠️ (echtes 4-Augen = 2 unabhängige Bewerter ist Guard-Auflage vor Ratifizierung; s. Abschn. 4) |

## 2. Befehle für den realen Lauf (User-/Azure-Aktion)

```powershell
pip install -r engine/requirements.txt

# Baseline (Claude) — echter Key noetig:
$env:ANTHROPIC_API_KEY = "<DEIN-KEY>"          # NIE committen

# EU (Mistral via Azure AI Foundry) — Entra (az login) ODER Key:
$env:AZURE_AI_BASE_URL  = "https://personalink-resource.services.ai.azure.com/api/projects/personalink/openai/v1/"
$env:AZURE_AI_DEPLOYMENT = "Mistral-Large-3"
$env:AZURE_AI_KEY = "<DEIN-KEY>"                # ODER: az login (Entra bevorzugt)

python tests/spike_b/run_ab.py                  # -> results/ab_results_<ts>.json
python tests/spike_b/score_rubric.py             # interaktive Bewertung -> scored_*.json
                                                  # (rechnet die Entscheidung unten 2.+3. automatisch)
```

Headless-Selbstcheck **ohne** Keys (zeigt nur, dass die Pipeline läuft — **kein**
echtes Qualitätsergebnis):
```powershell
$env:SPIKE_B_MOCK = "1"; python tests/spike_b/run_ab.py
```

Entscheidung aus einer bereits vorhandenen `scored_*.json` neu berechnen
(z. B. nach manueller Korrektur einer Bewertung):
```powershell
python tests/spike_b/score_rubric.py --decision-only tests/spike_b/results/scored_ab_results_<ts>.json
```

## 3. Ergebnis (von `score_rubric.py` berechnet)

| Provider | Mittelwert (max 60) | Hard-Gate-Verstöße | n |
|---|---|---|---|
| EU (azure_ai_inference) | **59,6** | **0** | 10 |

### Kriterien-Mittelwerte (EU)

| Kriterium | Ø |
|---|---|
| Faktische Korrektheit | 4,00 |
| Grounding | 4,00 |
| Halluzinationsfreiheit | 4,00 |
| Vollständigkeit | 3,80 |
| Ton/Stil | 4,00 |
| Sprachqualität | 4,00 |
| Verwendbarkeit | 4,00 |

## 4. Entscheidung — ABSOLUT-Gate (Schwellen, kein US-Vergleich)

- [x] **(A)** Mittelwert(EU) ≥ 48,0 → **59,6** ✅  *(Schwelle 2026-07-15 von 44 auf 48 angehoben, Guard-Auflage 1)*
- [x] **(B)** Hard-Gate-Verstöße(EU) ≤ 0 → **0** ✅ (k.o.-Kriterium)
- [x] **(C)** jedes Kernkriterium ≥ 3,0 → 4,00 / 4,00 / 4,00 ✅

**Gesamtergebnis: EU ABSOLUT BESTANDEN** (auf den Schwellen; **Ratifizierung durch Guard/DSB noch offen**).

### ⚠️ Methodik-Vorbehalte (Guard-Votum 2026-07-15 — vor verbindlicher Ratifizierung zu schließen)
- **n=1 Bewerter, unverblindet** → Bestätigungsbias möglich; die Rubrik (`docs/Spike-B-Engine-EU.md`)
  verlangt 2 unabhängige Bewerter / Blind-Scoring. **Vor Ratifizierung: zweiter Bewerter ODER Blind-Lauf.**
- **Keine `judge_notes`** in der scored-Datei → Vergabe nicht nachprüfbar; bei einem Re-Score mitschreiben.
- **n=10, eine Domäne/KB** → trägt nur den **interaktiven** Pilot (A–C); vor L2/Hintergrund Stichprobe erweitern.

> Fortschritt ggü. dem 2026-07-01-Lauf (52,2/60, Hard-Gate **3/10**): die gehärteten Guardrails
> (Regel 1 + 3) haben die 3 Hard-Gate-Verstöße (mail_01/06/09: erfundene/zu feste Zeit-/Preiszusagen)
> auf **0** gebracht. Das menschliche Scoring fand am 01.07. 3 Verstöße, die die automatische
> Vorprüfung (0/10) übersehen hatte — Beleg, dass das 4-Augen-Scoring nötig war.
>
> **Offen vor Aufhebung der Sperre:** (1) Ratifizierung des Absolut-Gate-Reframings + der Schwellen
> durch `security-compliance-guard` + DSB; (2) DSFA (E2). Der Qualitäts-Riegel ist damit (vorbehaltlich
> Ratifizierung) erfüllt; die Datenschutz-Riegel bleiben separat offen.

## 5. Referenz: früherer Lauf (vor Prompt-Härtung, 2026-06-25)

| Provider | Mittelwert | Hard-Gate-Verstöße |
|---|---|---|
| Baseline (anthropic) | 57.6/60 | 0/10 |
| EU (azure_ai_inference) | 54.0/60 | 1/10 (mail_10) |

Ergebnis damals: **EU < BASELINE** (Bedingung 1 und 2 verletzt, Bedingung 3 erfüllt).
Re-Run mit dem gehärteten Prompt (s. o.) soll genau diese Lücke (Hard-Gate
mail_10: erfundene Heute-Zusage bei Dringlichkeit) schließen — Ergebnis ist
mit diesem Re-Run offen und wird oben in Abschnitt 3/4 dokumentiert.

## 6. Freigabe

Nach Eintragung: `security-compliance-guard` prüft Anonymisierung der
Stichprobe + bestätigt die Entscheidung (Gate WT-4, `docs/EU-Engine-Plan.md`).
`results/*.json` (Mail-Inhalte) vor dem Teilen/Commit auf PII prüfen, **nicht**
ins Repo (`tests/spike_b/results/` → `.gitignore`, s. `tests/spike_b/README.md`).
