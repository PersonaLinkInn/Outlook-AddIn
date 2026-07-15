# Datenschutz-Folgenabschätzung (DSFA / DPIA) — EmailAssistant Outlook-Add-in — ENTWURF

**Stand: 2026-07-15 · Version: 0.1 (Entwurf) · Rechtsgrundlage: Art. 35 DSGVO**

> ⚠️ **Dies ist ein technisch fundierter ENTWURF, KEINE fertige DSFA und keine Rechtsberatung.**
> Er ist vom **Anbieter** (EmailAssistant) vorbereitet, um den **verantwortlichen Kunden** (den
> einsetzenden Betrieb) zu unterstützen. **Finalisierung, rechtliche Bewertung und Freigabe liegen beim
> Verantwortlichen zusammen mit seinem/seiner Datenschutzbeauftragten (DSB) / Justiziar/in.** Mit
> `[AUSZUFÜLLEN]` markierte Felder erfordern menschliche/juristische Entscheidung.
>
> **Bezug:** technischer Datenfluss + AVV-Kette + TOMs siehe `infra/Datenfluss-AVV.md` (nicht dupliziert).
> Qualitäts-/Sicherheitsnachweis der KI: `tests/spike_b/AB-RESULT-TEMPLATE.md`. Invarianten: `CLAUDE.md`.

---

## 0. DSFA-Pflicht (Schwellwertanalyse, Art. 35 Abs. 1)

Eine DSFA ist voraussichtlich **erforderlich** — mehrere Auslöser greifen:
- **Neue Technologie / KI** zur Verarbeitung personenbezogener Kommunikationsinhalte (DSK-Muss-Liste,
  „Einsatz von KI zur Verarbeitung personenbezogener Daten zur Steuerung der Interaktion mit Betroffenen"
  bzw. zur Bewertung/Kategorisierung).
- **Systematische, umfangreiche** Verarbeitung von Kommunikationsdaten — insbesondere im **geplanten
  Hintergrund-Betrieb** (server-seitige Auto-Kategorisierung / Entwurfs-Vorbereitung für **das gesamte
  Postfach**), nicht nur die einzelne vom Nutzer geöffnete Mail.
- **Beschäftigtenkontext** (Verarbeitung in Postfächern von Beschäftigten → mögliche
  Leistungs-/Verhaltenskontrolle, §26 BDSG, BetrVG §87).
- Ggf. **besondere Kategorien** (Art. 9) in freien Mailtexten (z. B. Gesundheitsangaben von Kunden).

→ Ergebnis der Schwellwertprüfung: **DSFA durchführen.** `[AUSZUFÜLLEN: formale Bestätigung durch DSB]`

---

## 1. Systematische Beschreibung der Verarbeitung (Art. 35 Abs. 7 lit. a)

### 1.1 Zweck
KI-gestützte Entlastung der E-Mail-Bearbeitung eines Betriebs: (a) Antwort-**Entwürfe** erstellen,
(b) Threads **zusammenfassen**, (c) eingehende Mails **kategorisieren/priorisieren**, (d) **Aufgaben**
aus Mails vorschlagen. **Ziel: Effizienz + Reaktionsqualität — der Versand bleibt beim Menschen.**

### 1.2 Betroffene Personengruppen
- **Externe Kommunikationspartner** (v. a. Kunden), die dem Betrieb schreiben — verarbeitet **ohne deren
  unmittelbare Handlung**. *Höchstes Schutzinteresse dieser DSFA.*
- **Beschäftigte** des Betriebs, deren Postfächer verarbeitet werden (Nutzer + ggf. weitere).
- Ggf. in Mailtexten genannte **Dritte**.

### 1.3 Datenarten
Mail-Inhalt (Betreff, Body, Absender/Empfänger), Signatur/Kontaktdaten, ggf. Anhänge-Metadaten;
das **Schreibstil-Profil** (anonymisiert) + **Signatur** des Nutzers als App-Einstellung.
Mailtexte können **unstrukturiert besondere Kategorien** (Art. 9) enthalten (z. B. Gesundheitsbezug).

### 1.4 Verarbeitungsschritte & Status (WICHTIG: Risikoprofil unterscheidet sich!)

| # | Schritt | Auslöser | Status | Datenexposition |
|---|---|---|---|---|
| A | Entwurf/Zusammenfassung/Kategorisierung der **geöffneten** Mail | Nutzer-Klick, Mail offen | **AKTIV (interaktiv)** | 1 Mail, transient, an EU-Engine |
| B | Aufgaben-Vorschlag aus Mail → To Do (nach 4-Augen-Bestätigung) | Nutzer-Klick | **AKTIV** | 1 Mail, keine Auto-Anlage/-Zuweisung |
| C | Schreibstil-Analyse aus **gesendeten** Mails | Nutzer-Klick (Setup) | **AKTIV** | client-seitig **anonymisiert** vor Versand |
| D | Server-seitige **Auto-Kategorisierung** des Posteingangs | eingehende Mail (Graph-Webhook) | **GEBAUT, DEFAULT AUS (gated)** | **gesamtes Postfach**, Hintergrund |
| E | **Hintergrund-Entwürfe** je eingehender Mail (L2, geplant) | eingehende Mail | **IN PLANUNG (gated)** | **gesamtes Postfach**, Hintergrund |
| F | Auto-Antwort für Standardfragen (L3, optional) | eingehende Mail | **KONZEPT, opt-in, BR-gated** | Auto-Versand-Kandidat — **gesondert zu bewerten** |

> **Für den Pilot maßgeblich:** Zunächst nur **A–C** (interaktiv, mit menschlicher Prüfung je Mail).
> **D/E/F erweitern die Verarbeitung systematisch auf das gesamte Postfach** und erhöhen das Risiko
> deutlich → **eigene DSFA-Ergänzung + Guard-Verdikt + ggf. Betriebsvereinbarung vor Scharfschaltung.**

### 1.5 Technischer Datenfluss & Empfänger/Subverarbeiter
Vollständig in `infra/Datenfluss-AVV.md`. Kern: Add-in → **Azure Function (Germany West Central, EU)** →
LLM. Mail-Inhalt nur **transient** im Function-Speicher, **nicht persistiert**; Telemetrie **ohne Inhalt**
(nur Korrelations-ID/Status/Latenz), Log-Retention 30 Tage.

> ⚠️ **WICHTIG — aktueller Betriebszustand (Guard-Befund 2026-07-15):** Der **aktive Default ist noch
> `AI_PROVIDER=anthropic` (api.anthropic.com, USA)** — der reale Umschalt auf die EU-Engine (Foundry-Rolle
> gesetzt + `AI_PROVIDER=azure_ai_inference` deployt) ist **noch nicht vollzogen** (`Datenfluss-AVV.md` §3,
> `EU-Engine-Gate-Entscheidung.md`). **Die EU-Datenresidenz für Mail-Inhalte ist damit derzeit NICHT
> erfüllt.** Der US-Pfad ist heute der **Normalpfad**, nicht nur ein Fallback. Solange nicht umgeschaltet:
> **nur synthetische/anonymisierte Daten** (IaC-verankert). Die „niedrig"-Restrisiken R1/R2 gelten **erst
> NACH** dem vollzogenen Provider-Switch. `[AUSZUFÜLLEN: US-Anthropic vor Echtdaten deaktivieren; falls je
> genutzt, SCC + TIA.]`

Subverarbeiter (EU-Zielzustand): **Microsoft Azure** (Hosting + Foundry-Plattform, Azure-DPA) +
**Mistral AI** (Modell als Sub-Sub via Foundry, FR/EU) — Mistral-Large-3, Azure AI Foundry, DataZone GWC.

### 1.6 Speicherdauer & Löschung / Betroffenenrechte (R9)
- **Mail-Inhalt:** **nicht gespeichert** (transiente Verarbeitung) → keine gesonderte Löschung nötig;
  Auskunft/Löschung zum Mailinhalt selbst erfolgt im Postfach (M365) beim Verantwortlichen.
- **Schreibstil-Profil + Signatur** (App-Einstellung, Azure Table Storage EU, keyed per Nutzer-OID):
  löschbar durch **Nutzer selbst** (Einstellungen → „Zurücksetzen" entfernt Roaming + localStorage; der
  Server-Datensatz wird via `/settings` mit leeren Werten überschrieben). Profil ist **anonymisiert**.
  `[AUSZUFÜLLEN: automatische Löschung bei Offboarding/Vertragsende; Löschfrist (z. B. 30 T nach
  Deaktivierung); Löschung auch der Server-Zeile bei Postfach-Deprovisionierung.]`
- **Freigabe-/Audit-Protokoll:** **hash-only** (kein Klartext, kein Personenbezug zum Mailinhalt), lokal +
  geplant persistiert; Kappung 200 Einträge. `[AUSZUFÜLLEN: Aufbewahrungsdauer/-zweck des Audit-Logs.]`
- **Betroffenenrechte-Prozess** (Art. 15–21) `[AUSZUFÜLLEN durch Verantwortlichen]`: Da Mailinhalte nicht
  persistiert werden, betrifft ein Auskunfts-/Löschersuchen v. a. das Postfach (M365) + das gespeicherte
  Stilprofil/Signatur/Audit-Log; Meldeweg + Fristen definieren.

---

## 2. Rechtsgrundlagen, Notwendigkeit & Verhältnismäßigkeit (Art. 35 Abs. 7 lit. b)

### 2.1 Rechtsgrundlagen `[AUSZUFÜLLEN/BESTÄTIGEN durch DSB]`
- **Externe (Kunden):** voraussichtlich **Art. 6 Abs. 1 lit. f** (berechtigtes Interesse an effizienter,
  qualitativer Geschäftskommunikation) — **Interessenabwägung (LIA) dokumentieren**; alternativ lit. b
  (Vertragsanbahnung/-erfüllung), soweit einschlägig.
- **Beschäftigte (Postfach-Inhaber):** **§26 BDSG** / **Betriebsvereinbarung**; bei Kategorisierung/
  Aufgabenzuordnung **BetrVG §87 Abs. 1 Nr. 6** (Verhaltens-/Leistungskontrolle) → **Betriebsrat**.
- **Art. 9 (besondere Kategorien)** in freien Texten: eigener Erlaubnistatbestand nötig (z. B. §22 BDSG)
  bzw. dokumentierte Bewertung, dass keine gezielte Verarbeitung besonderer Kategorien erfolgt.

### 2.2 Notwendigkeit / Verhältnismäßigkeit / Datenminimierung
- **Datenminimierung umgesetzt:** je Schritt nur nötige Daten; Mail-Inhalt transient; **kein Inhalt in
  Logs**; Schreibstil-Analyse **anonymisiert vor Versand** (Adressen/Namen/Telefon → Platzhalter,
  client-seitig, `styleAnalysis.ts`); Least-Privilege-Scopes.
- **Zweckbindung:** Verarbeitung nur zur Entwurfs-/Triage-Unterstützung; **keine** Profilbildung über
  Beschäftigte, **keine** automatische Leistungsbewertung.
- **Mildere Mittel geprüft:** interaktiver Betrieb (A–C) statt Vollautomatik; No-Auto-Send; EU-Engine
  statt US. `[AUSZUFÜLLEN: Abwägung durch Verantwortlichen dokumentieren.]`

---

## 3. Risiken für die Rechte und Freiheiten der Betroffenen (Art. 35 Abs. 7 lit. c)

Bewertung je Risiko: Eintrittswahrscheinlichkeit × Schwere → Restrisiko **nach** Maßnahmen (Abschnitt 4).
Werte `[AUSZUFÜLLEN/BESTÄTIGEN durch DSB]`; die Einordnungen unten sind ein technisch begründeter Vorschlag.

| R | Risiko | Betroffen | Vor Maßnahmen | Maßnahmen (Abschn. 4) | Restrisiko (Vorschlag) |
|---|---|---|---|---|---|
| R1 | **Vertraulichkeitsverlust** Mailinhalt (Übermittlung an LLM/Hoster) | Kunden, Dritte | hoch | EU-Residenz, transient, kein Logging, TOMs, AVV-Kette | **niedrig — ERST NACH EU-Switch**; aktuell US-Default → **derzeit erhöht** |
| R2 | **Drittlandtransfer** (US-Anthropic ist **aktueller Default**, s. §1.5) | Kunden | hoch | EU-Switch vollziehen + US deaktivieren; sonst SCC+TIA | **hoch bis zum Switch**, dann niedrig |
| R3 | **Unrichtige KI-Antwort** (falsche Zusage/Preis/Frist an Kunden) | Kunden, Betrieb | mittel–hoch | **primär: No-Auto-Send/4-Augen** (Mensch prüft jeden Versand); gehärtete Guardrails; Qualitätsgate | **niedrig** (s. u.) |
| R4 | **Leistungs-/Verhaltenskontrolle** Beschäftigter (Kategorien/Aufgaben) | Beschäftigte | mittel–hoch | kein Auto-Assign, BetrVG §87, Zweckbindung, hash-only-Audit | **niedrig–mittel**, `BR nötig` |
| R5 | **Unbefugter Zugriff / Datenabfluss** | alle | mittel | Key Vault, RBAC, TLS1.2+, keyless, Verschlüsselung at Rest | **niedrig** |
| R6 | **Automatisierte Einzelentscheidung** (Art. 22) | Kunden | — (aktuell) | Mensch entscheidet immer; **L3 gesondert** | **kein Art.-22-Fall** in A–E |
| R7 | **Verarbeitung besonderer Kategorien** (Art. 9) in freien Texten | Kunden | mittel | Zweckbindung + kurze Retention; **ABER: freie Mailtexte mit ggf. Gesundheits-/Art-9-Daten werden (transient) an Subverarbeiter Azure/Mistral ÜBERMITTELT** → eigener Erlaubnistatbestand nötig; „keine gezielte Art-9-Verarbeitung" trägt die Übermittlung allein NICHT | **offen** `[AUSZUFÜLLEN: Erlaubnistatbestand §22 BDSG o. ä. durch DSB]` |
| R8 | **Skalierung ohne Prüfung** (D/E: gesamtes Postfach im Hintergrund) | alle | **erhöht** | Feature default AUS, gated; L2 braucht eigenes Verdikt | **erst nach Ergänzung** |
| R9 | **Betroffenenrechte** (Auskunft/Löschung) erschwert | alle | mittel | Mail nicht persistiert; Settings löschbar | **niedrig**, `Prozess definieren` |

**Zu R3 (zentrale Risikominderung):** **Primärer Riegel ist die strukturelle No-Auto-Send-Freigabe** —
kein Entwurf verlässt das Haus ohne dass ein Mensch ihn im Outlook-Fenster prüft und selbst sendet
(technisch erzwungen, `fourEyes.ts`; guard-verifiziert). **Ergänzend** (begrenzt belastbares Indiz): das
Qualitäts-Scoring vom 2026-07-15 ergab 0/10 Hard-Gate-Verstöße und 59,6/60 nach Guardrail-Härtung
(vorher 3/10). **Vorbehalt (Guard 2026-07-15):** n=10 synthetische Mails, **1 Bewerter, unverblindet** →
kein statistischer Nachweis, sondern Stichprobe; die Aussagekraft trägt den interaktiven Pilot, **nicht**
den skalierten Hintergrundbetrieb (R8). Nachweis + Methodik-Vorbehalte: `tests/spike_b/AB-RESULT-TEMPLATE.md`.

---

## 4. Abhilfemaßnahmen & Garantien (Art. 35 Abs. 7 lit. d)

**Technisch (im Produkt umgesetzt, überwiegend testgestützt nachgewiesen):**
- **EU-Datenresidenz:** Hosting + LLM in Germany West Central (Azure DataZone); US-Fallback deaktivierbar/
  deaktiviert. (`infra/Datenfluss-AVV.md`)
- **No-Auto-Send / Vier-Augen technisch erzwungen:** einziger Office-Schreibpfad über das Freigabe-Gate;
  `displayReplyForm` **öffnet** nur, sendet nie; kein Sende-API im Add-in. (guard-verifiziert 2026-07-08)
- **No-Auto-Create / No-Auto-Assign** bei Aufgaben; **kein Art.-22-Automatismus** in A–E.
- **Gehärtete Grounding-Guardrails:** keine Zeit-/Preisangabe ausserhalb der Wissensbasis; Hedging
  verbatim; keine Garantiezusagen ohne Bedingung. (Qualitätsgate 0/10 Hard-Gate)
- **Datenminimierung:** Mailinhalt transient, kein Inhalt in Logs (nur Korrelations-ID), Retention 30 T;
  Schreibstil-Analyse **client-seitig anonymisiert**; hash-only-Audit.
- **Secrets/TOMs:** Key Vault, RBAC, TLS 1.2+, keyless Storage, Verschlüsselung at Rest, Least-Privilege.
- **KI-Kennzeichnung** (EU AI Act, Art. 50): KI-generierte Inhalte sind gekennzeichnet.
- **Least-Privilege-Scopes**; server-seitige Auto-Verarbeitung **default AUS** + gated.

**Organisatorisch (durch Verantwortlichen/Anbieter):** `[AUSZUFÜLLEN]`
- AVV zwischen Kunde ↔ Anbieter + dokumentierte TOMs; Subverarbeiter-Liste (Azure/Mistral).
- **Transparenz/Information** der betroffenen Kunden (Datenschutzhinweise: KI-Einsatz, EU-Verarbeitung).
- **Betriebsvereinbarung** (BetrVG §87) vor Kategorisierung/Aufgabenzuordnung von Beschäftigtenpostfächern.
- Prozesse für **Betroffenenrechte** (Auskunft/Löschung/Widerspruch) + Meldewege.
- Pen-Test / externes Sicherheitsreview vor Produktivbetrieb (Pilot-Restliste E7).
- Vor **D/E/F**: Admin-Consent (Least-Privilege), Renewal/Betrieb, **DSFA-Ergänzung** + Guard-Verdikt.

---

## 5. Ergebnis & Restrisiko

**Vorläufiges Ergebnis (Entwurf):** Für den **interaktiven Pilot-Betrieb (Schritte A–C)** mit
No-Auto-Send, Datenminimierung und dem dokumentierten Qualitäts-Gate erscheint das **Restrisiko
beherrschbar/niedrig** — **zwingend vorbehaltlich** `[AUSZUFÜLLEN]`: **(0) vollzogener EU-Provider-Switch**
(aktuell ist US-Anthropic Default → EU-Datenresidenz derzeit NICHT erfüllt, s. §1.5; **ohne Switch kein
Echtdatenbetrieb**), (1) LIA für Art. 6 f, (2) Betriebsvereinbarung/§26-BDSG-Bewertung, (3)
Transparenzhinweise, (4) AVV + TOMs finalisiert (`docs/AVV-Vorlage.md`, `docs/TOM.md`), (5) Art.-9-
Erlaubnistatbestand (R7), (6) Lösch-/Betroffenenrechts-Prozesse (§1.6). **Die Schritte D/E/F
(Hintergrund-Vollautomatik, Auto-Antwort) sind hier NICHT final bewertet** und erfordern eine **Ergänzung**
dieser DSFA + eigenes Guard-Verdikt vor Scharfschaltung.

> **Ergänzende Nachweise/Anlagen:** AVV-Vorlage `docs/AVV-Vorlage.md` (Art. 28), TOMs `docs/TOM.md`
> (Art. 32), Datenfluss `infra/Datenfluss-AVV.md`, Qualitäts-Gate `tests/spike_b/AB-RESULT-TEMPLATE.md`.
> **Offene Punkte (1)(2)(3)(5) + Art. 30** sind im Arbeitspaket `docs/DSFA-Restpunkte.md` ausgearbeitet
> (LIA, §26 BDSG/Betriebsrat, Transparenzhinweise/AI Act, Art.-9-Erlaubnistatbestand, VVT-Gerüst) — je
> mit Entwurf und markierter DSB/Justiziar-Entscheidung. Blind-Ratifizierung des Gates:
> `tests/spike_b/BLIND-RESCORING-PROZEDUR.md`.

**Konsultation der Aufsichtsbehörde (Art. 36):** nur nötig, wenn nach Maßnahmen ein **hohes Restrisiko**
verbleibt. Nach jetziger Einschätzung für A–C **nicht** erforderlich; für D–F **erneut zu prüfen**.
`[AUSZUFÜLLEN: Entscheidung durch DSB.]`

---

## 6. Verantwortlichkeiten & Zeichnung `[AUSZUFÜLLEN]`

| Rolle | Person/Stelle | Datum | Unterschrift |
|---|---|---|---|
| Verantwortlicher (einsetzender Betrieb) | `[…]` | | |
| Datenschutzbeauftragte/r (DSB) | `[…]` | | |
| Auftragsverarbeiter (Anbieter EmailAssistant) | `[…]` | | |
| Betriebsrat (falls Beschäftigtenpostfächer) | `[…]` | | |

**Review-Turnus:** DSFA bei jeder wesentlichen Änderung (insb. Scharfschalten von D/E/F, Provider-Wechsel,
neuer Subverarbeiter) aktualisieren. Nächste Prüfung: `[Datum]`.
