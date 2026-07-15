# DSFA-Restpunkte — Arbeitspaket zur Finalisierung

> **Status: ENTWURF, keine Rechtsberatung.** Ergänzt `docs/DSFA-Entwurf.md` (Art. 35).
> Dieses Paket arbeitet die in `DSFA-Entwurf.md` §5 als offen markierten Punkte aus,
> soweit ohne Justiziar/DSB möglich, und markiert jede verbleibende Entscheidung.
> **Reihenfolge-Hinweis:** ohne den in §1.5/§5 genannten **EU-Provider-Switch**
> (aktuell US-Anthropic Default → Residenz nicht erfüllt) trägt keiner der folgenden
> Punkte einen Echtdatenbetrieb.

Offene Punkte aus `DSFA-Entwurf.md` §5: **(1)** LIA (Art. 6 I f) · **(2)** §26 BDSG /
Betriebsvereinbarung · **(3)** Transparenzhinweise (Art. 13/14) · **(5)** Art.-9-
Erlaubnistatbestand · **Art. 30** VVT (Guard-Hinweis). *(4) AVV + TOMs liegen als
Entwurf vor: `docs/AVV-Vorlage.md`, `docs/TOM.md`; (6) Lösch-/Betroffenenrechte:
`DSFA-Entwurf.md` §1.6.)*

---

## 1. LIA — Interessenabwägung (Art. 6 I f DSGVO)

*Nur relevant, falls die Verarbeitung auf berechtigtes Interesse gestützt wird. Bei
reiner Auftragsverarbeitung für den Kunden ist der **Kunde** Verantwortlicher und
liefert die Rechtsgrundlage — dann ist diese LIA seine, nicht unsere. Klären: Rolle
je Vertrag (Auftragsverarbeiter vs. Verantwortlicher).*

**a) Zweck (berechtigtes Interesse):** Effiziente, qualitätsgesicherte Bearbeitung
eingehender Kunden-E-Mails durch KI-gestützte **Antwort-Entwürfe** (kein Versand).

**b) Erforderlichkeit:** Der Zweck ist nicht mit milderen Mitteln gleich wirksam
erreichbar; die Verarbeitung ist auf das Nötige begrenzt:
- Mailinhalt wird **nur transient** verarbeitet (kein Persistieren des Inhalts),
- **kein Mailinhalt in Logs** (nur Korrelations-ID/Status/Latenz),
- dauerhaft gespeichert werden **nur** Stilprofil + Signatur je Nutzer (Table
  Storage, OID-Keyed) — keine Korrespondenten-Daten.

**c) Abwägung (Interessen/Rechte der Betroffenen):**
| Pro Verarbeitung | Schutz der Betroffenen (mildernd) |
|---|---|
| Schnellere, konsistentere Antworten; Entlastung der Mitarbeiter | **No-Auto-Send / 4-Augen**: KI erzeugt nur Entwürfe, ein Mensch gibt frei |
| Qualitäts-Gate gegen erfundene Zusagen (Hard-Gate = 0) | **EU-Datenresidenz** (nach Switch), keine US-Übermittlung |
| KI-Kennzeichnung (Transparenz, EU AI Act) | Datenminimierung, 30-Tage-Log-Retention, Verschlüsselung in Transit/at Rest |

**d) Vernünftige Erwartung der Betroffenen:** Korrespondenten erwarten, dass ihre
Mail zur Beantwortung verarbeitet wird; KI-Unterstützung ist offenzulegen (s. §3).

**Entscheidung DSB/Justiziar:** Ergebnis der Abwägung + Opt-out-/Widerspruchsweg
(Art. 21) festlegen. **Offen.**

---

## 2. §26 BDSG / Betriebsvereinbarung (Beschäftigtendaten & Mitbestimmung)

Betrifft die **Mitarbeiter**, deren Postfächer/Arbeit das System berührt.

- **Leistungs-/Verhaltenskontrolle (BetrVG §87 I Nr. 6):** Sobald KI Aufgaben aus
  Mails erkennt und **zuweist** (CRM-Light, To Do/Planner), kann das eine technische
  Einrichtung zur Verhaltens-/Leistungsüberwachung sein → **Betriebsrat frühzeitig
  einbinden**, bevor scharf geschaltet wird.
- **Zweckbindung Beschäftigtendaten (§26 BDSG):** Stilprofil/Signatur je Nutzer nur
  zum Zweck der Entwurfserstellung; keine Auswertung der Mitarbeiter-Performance.
- **Checkliste Betriebsvereinbarung (Entwurfsgerüst):**
  - [ ] Zweck & Umfang (nur Entwürfe, kein Auto-Versand, keine Scoring-/Ranking-Nutzung)
  - [ ] Welche Daten je Mitarbeiter (Stilprofil, Signatur — keine Inhalts-Historie)
  - [ ] Keine heimliche Überwachung; Transparenz ggü. Belegschaft
  - [ ] Löschung bei Ausscheiden (s. `DSFA-Entwurf.md` §1.6)
  - [ ] Mitbestimmung bei Aufgaben-Zuweisung (CRM) explizit geregelt

**Entscheidung Kunde/Betriebsrat:** je Pilotkunde. **Offen (kundenspezifisch).**

---

## 3. Transparenzhinweise (Art. 13/14 DSGVO) + EU AI Act

**a) Gegenüber Korrespondenten (Betroffene der Mailinhalte):** In die Datenschutz-
erklärung/Signatur aufnehmen (Textbaustein-Entwurf):

> *„Zur Bearbeitung Ihrer Anfrage setzen wir ein KI-gestütztes System ein, das
> Antwort-**Entwürfe** erstellt. Jede Antwort wird vor dem Versand durch einen
> Mitarbeiter geprüft und freigegeben (kein automatisierter Versand). Die
> Verarbeitung erfolgt auf Servern in der EU. Es findet **keine automatisierte
> Entscheidung** mit rechtlicher Wirkung i. S. v. Art. 22 DSGVO statt."*

**b) KI-Kennzeichnung (EU AI Act, begrenztes Risiko):** KI-erzeugte Entwürfe/Aufgaben
sind **im UI als KI gekennzeichnet** (`ki_generiert: true`; Marker „KI · …"). Bei
der Einstufung dokumentieren: **begrenztes Risiko**, kein Hochrisiko-System (keine
Art.-22-Automatik, menschliche Freigabe).

**c) Art. 22 (keine ausschließlich automatisierte Entscheidung):** Durch die
4-Augen-Freigabe strukturell ausgeschlossen — als tragendes Argument festhalten.

**Entscheidung DSB:** finalen Wortlaut + Platzierung (Website/Signatur) freigeben.
**Offen (Wortlaut steht als Entwurf).**

---

## 4. Art. 9 DSGVO — besondere Kategorien (R7)

E-Mails **können** unabsichtlich besondere Kategorien enthalten (Gesundheit,
Gewerkschaft, Religion …), ohne dass wir sie anfordern.

- **Faktische Lage:** Wir fordern keine Art.-9-Daten an; sie können aber im freien
  Text auftauchen (kein Filtern möglich, ohne den Inhalt zu lesen).
- **Erlaubnistatbestand:** Für den **Verantwortlichen (Kunde)** ist der Tatbestand
  je Branche zu prüfen (z. B. Art. 9 II b/h, oder Einwilligung). **Berufsgeheimnis-
  träger** (§203 StGB: Anwälte/Ärzte/Steuerberater) → **eigener Riegel**: ggf.
  EU-only/on-prem + Sondervereinbarung, ggf. aus dem Pilot ausnehmen.
- **Mildernd:** No-Auto-Send, EU-Residenz, transiente Verarbeitung, kein Inhalt im
  Log, kein Training auf Kundendaten (im AVV/Subprozessor-Vertrag zusichern lassen).

**Entscheidung DSB/Justiziar:** Pilotbranchen ohne Berufsgeheimnis wählen **oder**
Art.-9-Tatbestand + Zusatzmaßnahmen dokumentieren. **Offen.**

---

## 5. Art. 30 — Verzeichnis von Verarbeitungstätigkeiten (VVT)

Guard-Hinweis aus `DSFA-Entwurf.md` §5. VVT-Eintrag (Entwurfsgerüst):

| Feld | Inhalt (Entwurf) |
|---|---|
| Bezeichnung | KI-gestützte E-Mail-Antwort-Entwürfe (Outlook-Add-in) |
| Zwecke | Entwurfserstellung, Triage/Kategorisierung, Aufgaben-Erkennung |
| Betroffene | Korrespondenten (Mailabsender); Mitarbeiter (Postfachnutzer) |
| Datenkategorien | Mailinhalt (transient); Stilprofil + Signatur je Nutzer (persistent) |
| Empfänger/Subverarbeiter | Microsoft Azure (GWC/EU); Mistral AI via Azure AI Foundry — s. `infra/Datenfluss-AVV.md` |
| Drittland | im EU-Modus **keines**; US nur solange `AI_PROVIDER=anthropic` (dann SCC/TIA) |
| Löschfristen | Logs 30 Tage; Stilprofil/Signatur bis Widerruf/Ausscheiden (§1.6) |
| TOMs | `docs/TOM.md` |

**Entscheidung Verantwortlicher:** ins geführte VVT übernehmen (Kunde und/oder wir,
je Rolle). **Offen (Gerüst steht).**

---

## 6. Zusammenfassung — was noch wen braucht

| Punkt | Status | Wer entscheidet |
|---|---|---|
| (1) LIA | Entwurf/Abwägung steht | DSB/Justiziar (+ Rollenklärung AV vs. Verantwortlicher) |
| (2) §26/Betriebsrat | Checkliste steht | Kunde + Betriebsrat (je Pilot) |
| (3) Transparenz/AI Act | Wortlaut-Entwurf steht | DSB (Freigabe Wortlaut) |
| (5) Art. 9 | Analyse steht | DSB/Justiziar (Branchenwahl) |
| Art. 30 VVT | Gerüst steht | Verantwortlicher |
| (0) EU-Switch | Code+Rolle+Qualität fertig | Azure-Aktion (App-Setting) + Ratifizierung |

> Nach Abschluss dieser Punkte + bestandener Blind-Ratifizierung
> (`tests/spike_b/BLIND-RESCORING-PROZEDUR.md`) kann `security-compliance-guard`/DSB
> die Aufhebung der „nur synthetische Mails"-Sperre bewerten (`infra/Datenfluss-AVV.md`
> Abschnitt 3).
