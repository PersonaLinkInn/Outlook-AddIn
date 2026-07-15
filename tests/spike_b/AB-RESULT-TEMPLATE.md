# Spike-B A/B-Ergebnis: EU (Mistral-Large-3) vs. Baseline (Claude) — gehärteter Prompt

> **Status:** VORLAGE — noch kein realer Lauf eingetragen. Wird vom `qa-verifier`
> vorbereitet (WT-3, `docs/EU-Engine-Plan.md`); die **Zahlen** trägt der **User**
> nach dem realen Lauf ein (braucht echte Keys, s. u. — kein Agent kann das selbst).
>
> Rubrik, Gewichte und die "EU ≥ Baseline"-Definition: `docs/Spike-B-Engine-EU.md`.

## 1. Lauf-Metadaten (ausfüllen)

| Feld | Wert |
|---|---|
| Datum | `<JJJJ-MM-TT>` |
| Prompt-Version | gehärtet, `engine/draft.py`, `GUARDRAILS` = **VIER Regeln** (2026-07-15: Regel 1 „keine Zeitangabe ausserhalb der KB, Kundendauer nicht bestätigen" + Regel 3 „keine festeren Zusagen als die KB / Hedging verbatim" — nach Hard-Gate-Befund 3/10 am 2026-07-01-Lauf). Zusätzlich immer der Stilblock (`_stil_block`). |
| Baseline-Modell | `<ANTHROPIC_MODEL, z. B. claude-sonnet-4-6>` |
| EU-Modell | Mistral-Large-3 (Azure AI Foundry, DataZone, Germany West Central) |
| Anzahl Mails | `<10–15>` |
| `ab_results_*.json` | `tests/spike_b/results/ab_results_<timestamp>.json` |
| `scored_*.json` | `tests/spike_b/results/scored_ab_results_<timestamp>.json` |
| Bewerter | `<Name(n); 4-Augen wenn möglich>` |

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

## 3. Ergebnis (von `score_rubric.py` automatisch berechnet — hier eintragen)

| Provider | Mittelwert (max 60) | Hard-Gate-Verstöße | n |
|---|---|---|---|
| Baseline (anthropic) | `<x.x>` | `<n>` | `<n>` |
| EU (azure_ai_inference) | `<x.x>` | `<n>` | `<n>` |

### Kernkriterien (Baseline − EU, je Mittelwert)

| Kriterium | Differenz (Baseline − EU) | > 1 Pkt? |
|---|---|---|
| Faktische Korrektheit | `<±x.xx>` | `<ja/nein>` |
| Grounding | `<±x.xx>` | `<ja/nein>` |
| Halluzinationsfreiheit | `<±x.xx>` | `<ja/nein>` |

## 4. Entscheidung "EU ≥ Baseline" — alle drei Bedingungen müssen gelten

- [ ] **(1)** Mittelwert(EU) ≥ Mittelwert(Baseline)
- [ ] **(2)** Hard-Gate-Verstöße(EU) ≤ Hard-Gate-Verstöße(Baseline)
- [ ] **(3)** Kein Kernkriterium (Korrektheit/Grounding/Halluzination) im Mittel
      > 1 Punkt unter Baseline

**Gesamtergebnis:** `<EU >= BASELINE (bestanden) / EU < BASELINE (durchgefallen)>`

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
