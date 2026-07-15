# DSB-/Justiziar-Dossier — DSFA EmailAssistant (Snapshot)

Dieser Ordner bündelt die Unterlagen für die datenschutzrechtliche Prüfung in
**Lesereihenfolge**. Es sind **Kopien** (Snapshot); die maßgebliche, gepflegte
Fassung liegt im Repo an den unten genannten Pfaden.

| # | Datei | Repo-Quelle | Zweck |
|---|---|---|---|
| 1 | `1_DSFA-Entwurf.md` | `docs/DSFA-Entwurf.md` | DSFA nach Art. 35 (Beschreibung, Risiken R1–R9, Ergebnis §5) |
| 2 | `2_DSFA-Restpunkte.md` | `docs/DSFA-Restpunkte.md` | **Offene Punkte + Entscheidungen:** LIA (Art. 6 I f), §26 BDSG/Betriebsrat, Transparenz/AI Act, Art. 9, Art. 30 VVT |
| 3 | `3_AVV-Vorlage.md` | `docs/AVV-Vorlage.md` | Auftragsverarbeitung (Art. 28) |
| 4 | `4_TOM.md` | `docs/TOM.md` | Technisch-organisatorische Maßnahmen (Art. 32) |
| 5 | `5_Datenfluss-AVV.md` | `infra/Datenfluss-AVV.md` | Datenfluss + Subverarbeiter-Kette (Azure → Mistral, EU) |
| 6 | `6_EU-Engine-Gate-Entscheidung.md` | `docs/EU-Engine-Gate-Entscheidung.md` | Qualitäts-Gate-Reframing + Guard-Votum |
| 7 | `7_AB-Qualitaetsnachweis.md` | `tests/spike_b/AB-RESULT-TEMPLATE.md` | Qualitäts-Nachweis (Absolut-Gate 59,6/60) |

**Zu entscheiden** (aus Datei 2, §6): Rollenklärung Auftragsverarbeiter vs.
Verantwortlicher · LIA-Ergebnis · Transparenz-Wortlaut · Art.-9-Branchenwahl
(Berufsgeheimnisträger-Riegel) · VVT-Übernahme · §26/Betriebsrat je Pilotkunde.

> **Alle Dokumente sind Entwürfe, keine Rechtsberatung.** Vorbedingung für jeden
> Echtdatenbetrieb bleibt der EU-Provider-Switch (aktuell US-Anthropic Default →
> Datenresidenz nicht erfüllt). Snapshot neu ziehen, falls die Repo-Quellen sich ändern.
