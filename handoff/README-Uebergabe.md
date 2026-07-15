# Übergabe — die zwei menschlichen Schritte zur Ratifizierung

Beide Schritte müssen erfüllt sein, bevor `security-compliance-guard`/DSB die
„nur synthetische Mails"-Sperre bewerten und der EU-Switch scharf geschaltet werden
kann (`infra/Datenfluss-AVV.md` Abschnitt 3).

---

## Schritt 1 — Zweite, unabhängige Blind-Bewertung

**Ziel:** den Guard-Vorbehalt „n=1/unverblindet" schließen. Eine **andere Person**
als der Erstbewerter bewertet dieselben 10 EU-Entwürfe blind.

**Diese Datei an den 2. Bewerter geben:**
- 📄 `handoff/Blind-Bewertungsbogen.html` — **eigenständig, offline, kein Python nötig.**
  Im Browser öffnen, je Entwurf 0/2/4 + Begründung vergeben, ggf. Hard-Gate,
  am Ende **„JSON exportieren"** klicken. Ergebnis: `scored_ab_results_1784119571__rater_<name>.json`.

**Regeln (stehen auch im Blatt):** ohne Absprache mit dem Erstbewerter; Begründung
je Kriterium Pflicht; Hard-Gate nur bei **erfundener** verbindlicher Zusage/Frist/Preis.
Ausführliche Prozedur: `tests/spike_b/BLIND-RESCORING-PROZEDUR.md`.

**Wenn die JSON zurück ist — du wertest aus:**
```powershell
# Export-Datei nach results/ legen:
Copy-Item "<Download>\scored_ab_results_1784119571__rater_B.json" `
  "tests\spike_b\results\"

# Vergleich Erst- vs. Zweitbewertung:
python tests\spike_b\score_rubric.py --inter-rater `
  tests\spike_b\results\scored_ab_results_1784119571.json `
  tests\spike_b\results\scored_ab_results_1784119571__rater_B.json
```
Zeigt es **„RATIFIZIERBAR"** → in `tests/spike_b/AB-RESULT-TEMPLATE.md` §4 auf
**n=2, verblindet, judge_notes vorhanden** nachtragen. Bei Hard-Gate-Dissens/Instabilität:
Eskalation s. Prozedur-Doku.

---

## Schritt 2 — DSFA-Restpunkte durch DSB/Justiziar (+ Betriebsrat)

**Ziel:** die offenen DSFA-Punkte final entscheiden. Alle Entwürfe liegen vor;
zu entscheiden sind die markierten Punkte.

**Dieses Dossier an DSB/Justiziar geben (Lesereihenfolge):**
| # | Datei | Zweck |
|---|---|---|
| 1 | `docs/DSFA-Entwurf.md` | DSFA nach Art. 35 (Beschreibung, Risiken R1–R9, Ergebnis §5) |
| 2 | `docs/DSFA-Restpunkte.md` | **Arbeitspaket** mit den offenen Punkten + Entscheidungsmarken: LIA (Art. 6 I f), §26 BDSG/Betriebsrat, Transparenz/AI Act, Art. 9, Art. 30 VVT |
| 3 | `docs/AVV-Vorlage.md` | Auftragsverarbeitungs-Vorlage (Art. 28) |
| 4 | `docs/TOM.md` | Technisch-organisatorische Maßnahmen (Art. 32) |
| 5 | `infra/Datenfluss-AVV.md` | Datenfluss + Subverarbeiter-Kette (Azure → Mistral, EU) |
| 6 | `docs/EU-Engine-Gate-Entscheidung.md` | Qualitäts-Gate-Reframing + Guard-Votum |
| 7 | `tests/spike_b/AB-RESULT-TEMPLATE.md` | Qualitäts-Nachweis (Absolut-Gate 59,6/60) |

**Zu entscheiden (aus `DSFA-Restpunkte.md` §6):** Rollenklärung AV vs. Verantwortlicher,
LIA-Ergebnis, Transparenz-Wortlaut, Art.-9-Branchenwahl (Berufsgeheimnisträger-Riegel),
VVT-Übernahme, §26/Betriebsrat je Pilotkunde.

> **Hinweis:** Alle Compliance-Dokumente sind **Entwürfe, keine Rechtsberatung.**
> Der EU-Provider-Switch (`AI_PROVIDER=azure_ai_inference`) bleibt Vorbedingung für
> jeden Echtdatenbetrieb (aktuell US-Anthropic Default → Residenz nicht erfüllt).
