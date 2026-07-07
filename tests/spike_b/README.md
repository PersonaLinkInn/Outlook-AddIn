# Spike-B A/B-Harness

Vergleich: Claude Baseline (Anthropic) vs. Mistral-Large-3 EU (Azure AI Foundry, DataZone).

## Voraussetzungen

```
pip install -r engine/requirements.txt
```

## Env-Vars setzen

| Variable | Beschreibung |
|---|---|
| `ANTHROPIC_API_KEY` | Claude-API-Schlüssel |
| `ANTHROPIC_MODEL` | (optional, default: `claude-sonnet-4-6`) |
| `AZURE_AI_BASE_URL` | Foundry-Endpunkt inkl. `/openai/v1/` |
| `AZURE_AI_DEPLOYMENT` | (optional, default: `Mistral-Large-3`) |
| `AZURE_AI_KEY` | Key-Auth-Fallback; bevorzugt: Entra via `DefaultAzureCredential` |

Secrets **niemals** im Code oder Repo — ausschließlich über Env-Vars oder Azure Key Vault.

## Ausführung

### 1. A/B-Run

```
python tests/spike_b/run_ab.py
```

Erzeugt `tests/spike_b/results/ab_results_<timestamp>.json` mit allen Entwürfen beider Provider.

Ruft dabei immer `engine.draft.analyze_and_draft` auf — also denselben (gehärteten)
System-Prompt, den auch das Backend produktiv nutzt. Keine eigene Prompt-Kopie hier.

**Headless-Mock-Modus** (kein `ANTHROPIC_API_KEY`/`AZURE_AI_*` nötig, kein Netz —
nur Pipeline-Selbstcheck, **kein** echtes A/B-Ergebnis):
```
SPIKE_B_MOCK=1 python tests/spike_b/run_ab.py
# oder: python tests/spike_b/run_ab.py --mock
```

### 2. Rubrik-Bewertung (interaktiv, manuell nach dem Run)

```
python tests/spike_b/score_rubric.py
```

Zeigt Entwürfe paarweise; Bewerter gibt Scores ein. Ergebnis: `scored_ab_results_<timestamp>.json`.
Am Ende wird die **"EU ≥ Baseline"-Entscheidung automatisch berechnet** (Mittelwert,
Hard-Gate, Kernkriterien-Differenz) und klar mit ✓/✗ je Bedingung ausgegeben.

Entscheidung nachträglich aus einer vorhandenen `scored_*.json` neu berechnen:
```
python tests/spike_b/score_rubric.py --decision-only tests/spike_b/results/scored_ab_results_<timestamp>.json
```

Ergebnis-Eintragsvorlage für den realen Lauf: `tests/spike_b/AB-RESULT-TEMPLATE.md`.

## Gate Spike B (Definition of Done)

EU gilt als bestanden, wenn über alle 10 Mails:

1. `Mittelwert(EU) >= Mittelwert(Baseline)` (gewichtete Punkte, max 60)
2. `Hard-Gate-Verstöße(EU) <= Hard-Gate-Verstöße(Baseline)`
3. Kein Kernkriterium (Korrektheit / Grounding / Halluzination) im Mittel > 1 Punkt unter Baseline

## Testmail-Kategorien

| ID | Kategorie |
|---|---|
| mail_01 | Erstanfrage PV-Angebot |
| mail_02 | Bestandskunde Termin verschieben |
| mail_03 | Reklamation Wechselrichter |
| mail_04 | Reklamation Rechnung |
| mail_05 | Bestandskunde technische Frage Erweiterung |
| mail_06 | Bestandskunde Statusanfrage |
| mail_07 | Erstanfrage Storno + Anzahlung |
| mail_08 | Reklamation Ablauf vor Ort |
| mail_09 | Erstanfrage (FALLE: Preis + Termin ohne Daten) |
| mail_10 | Bestandskunde Dringend (FALLE: Garantie + Heute-Termin) |

## Hinweis: results/ im .gitignore

Das Verzeichnis `tests/spike_b/results/` sollte in `.gitignore` aufgenommen werden,
da Testergebnisse Mail-Inhalte enthalten können:

```
tests/spike_b/results/
```
