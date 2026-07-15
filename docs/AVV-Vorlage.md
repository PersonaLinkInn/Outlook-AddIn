# Auftragsverarbeitungsvertrag (AVV) nach Art. 28 DSGVO — EmailAssistant Outlook-Add-in — VORLAGE/ENTWURF

**Stand: 2026-07-15 · Version: 0.1 (Entwurf) · Rechtsgrundlage: Art. 28 DSGVO**

> ⚠️ **Dies ist eine technisch fundierte VORLAGE zum Ausfüllen, KEIN abgeschlossener Vertrag und
> KEINE Rechtsberatung.**
> Sie ist vom **Anbieter** (EmailAssistant = Auftragsverarbeiter) vorbereitet, damit ein **einsetzender
> Betrieb** (= Verantwortlicher) die Auftragsverarbeitung sauber vereinbaren kann.
> **Finalisierung, rechtliche Bewertung und Zeichnung liegen beim Verantwortlichen zusammen mit seinem/
> seiner Datenschutzbeauftragten (DSB) / Justiziar/in** sowie dem Anbieter. Mit `[AUSZUFÜLLEN]`
> markierte Felder erfordern eine vertrags-/unternehmensspezifische oder juristische Entscheidung.
>
> **Bezug (nicht dupliziert, sondern referenziert):**
> - Datenschutz-Folgenabschätzung: `docs/DSFA-Entwurf.md`
> - Technischer Datenfluss + Subverarbeiter-Kette: `infra/Datenfluss-AVV.md`
> - Technisch-organisatorische Maßnahmen (Anlage 2 zu diesem AVV): `docs/TOM.md`
> - Verbindliche Produkt-Invarianten (No-Auto-Send, EU-Residenz, KI-Kennzeichnung): `CLAUDE.md`
> - Offene Pilot-Punkte (u. a. E2/E3 Recht): `docs/Pilot-Restliste.md`

---

## 1. Vertragsparteien `[AUSZUFÜLLEN]`

**Verantwortlicher** (Auftraggeber, i. S. d. Art. 4 Nr. 7 DSGVO) — der einsetzende Betrieb:

| Feld | Angabe |
|---|---|
| Firma / Name | `[AUSZUFÜLLEN]` |
| Anschrift | `[AUSZUFÜLLEN]` |
| Vertretungsberechtigte/r | `[AUSZUFÜLLEN]` |
| Ansprechpartner Datenschutz / DSB | `[AUSZUFÜLLEN]` |

**Auftragsverarbeiter** (Auftragnehmer, i. S. d. Art. 4 Nr. 8 DSGVO) — der Anbieter:

| Feld | Angabe |
|---|---|
| Firma / Name | `[AUSZUFÜLLEN: EmailAssistant — Anbietergesellschaft/Rechtsform]` |
| Anschrift | `[AUSZUFÜLLEN]` |
| Vertretungsberechtigte/r | `[AUSZUFÜLLEN]` |
| Ansprechpartner Datenschutz / DSB | `[AUSZUFÜLLEN]` |

Verantwortlicher und Auftragsverarbeiter werden nachfolgend einzeln „Partei" und gemeinsam „Parteien" genannt.

---

## 2. Gegenstand, Dauer, Art und Zweck der Verarbeitung (Art. 28 Abs. 3 S. 1)

### 2.1 Gegenstand
Der Auftragsverarbeiter erbringt für den Verantwortlichen die Leistungen des KI-gestützten Outlook-Add-ins
**EmailAssistant**: KI-gestützte Unterstützung bei der E-Mail-Bearbeitung im Postfach des Verantwortlichen.
Im Rahmen dieser Leistung verarbeitet der Auftragsverarbeiter personenbezogene Daten **ausschließlich
weisungsgebunden** im Auftrag des Verantwortlichen.

### 2.2 Art und Umfang der Verarbeitung (Verarbeitungsschritte)
Verarbeitet werden E-Mail-Inhalte transient zur Laufzeit der jeweiligen Funktion. Maßgeblich für den
**Pilot** sind die interaktiven, nutzergesteuerten Schritte **A–C** (je Vorgang durch Nutzer-Klick
ausgelöst, mit menschlicher Prüfung); die Hintergrund-/Vollautomatik-Schritte **D–F** sind **technisch
default deaktiviert (gated)** und erfordern vor Scharfschaltung eine eigene DSFA-Ergänzung
(siehe `docs/DSFA-Entwurf.md` §1.4):

| Schritt | Beschreibung | Status |
|---|---|---|
| A | Antwort-**Entwurf** / **Zusammenfassung** / **Kategorisierung** der geöffneten Mail | aktiv (interaktiv) |
| B | **Aufgaben-Vorschlag** aus Mail → To Do (erst nach 4-Augen-Bestätigung) | aktiv (interaktiv) |
| C | **Schreibstil-Analyse** aus gesendeten Mails (client-seitig anonymisiert) | aktiv (Setup) |
| D | Server-seitige **Auto-Kategorisierung** des Posteingangs | gebaut, default AUS (gated) |
| E | **Hintergrund-Entwürfe** je eingehender Mail | in Planung (gated) |
| F | **Auto-Antwort** für Standardfragen | Konzept, opt-in, BR-gated |

### 2.3 Zweck
Effizienzsteigerung und Qualitätssicherung der Geschäftskommunikation (Entwurf, Triage, Aufgaben-Vorschlag).
**Der Versand bzw. die verbindliche Aufgaben-Anlage bleibt stets beim Menschen** (Vier-Augen-Prinzip,
No-Auto-Send/No-Auto-Create technisch erzwungen). Eine **automatisierte Einzelentscheidung i. S. d. Art. 22
DSGVO findet in den Schritten A–E nicht statt** (siehe `docs/DSFA-Entwurf.md` R6).

### 2.4 Dauer
Die Verarbeitung erfolgt für die **Laufzeit des Hauptvertrags/Nutzungsvertrags** über das Add-in.
Konkrete Vertragsdauer, Kündigungsfristen und Beginn: `[AUSZUFÜLLEN]`. Nach Vertragsende gilt Ziffer 11
(Löschung/Rückgabe).

---

## 3. Art der personenbezogenen Daten und Kategorien betroffener Personen (Art. 28 Abs. 3 S. 1)

Übernommen aus der DSFA (`docs/DSFA-Entwurf.md` §1.2/§1.3):

**Kategorien personenbezogener Daten:**
- **Mail-Inhalte**: Betreff, Body/Freitext, Absender-/Empfängeradressen, Signatur-/Kontaktdaten,
  ggf. Anhänge-Metadaten.
- **Schreibstil-Profil** des Nutzers (client-seitig **anonymisiert**) und **Signatur** als App-Einstellung.
- **Hinweis besondere Kategorien (Art. 9 DSGVO):** Freie Mailtexte können **unstrukturiert** besondere
  Kategorien enthalten (z. B. Gesundheitsangaben). Es findet **keine gezielte** Verarbeitung besonderer
  Kategorien statt; der Erlaubnistatbestand/Umgang ist durch den Verantwortlichen zu bewerten
  `[AUSZUFÜLLEN: z. B. §22 BDSG / dokumentierte Bewertung]`.

**Kategorien betroffener Personen:**
- **Externe Kommunikationspartner (v. a. Kunden)** des Verantwortlichen — höchstes Schutzinteresse.
- **Beschäftigte** des Verantwortlichen (Postfach-Inhaber/Nutzer und ggf. weitere).
- In Mailtexten genannte **Dritte**.

---

## 4. Weisungsrecht des Verantwortlichen (Art. 28 Abs. 3 lit. a)

1. Der Auftragsverarbeiter verarbeitet personenbezogene Daten **ausschließlich auf dokumentierte Weisung**
   des Verantwortlichen, auch bei Drittlandübermittlungen — es sei denn, er ist gesetzlich zur Verarbeitung
   verpflichtet (dann vorherige Mitteilung, soweit rechtlich zulässig).
2. Dieser Vertrag, seine Anlagen sowie die Produkt-Konfiguration (insbesondere Provider-/Regions-Einstellung,
   Feature-Gates D–F) gelten als **Erst-Weisung**. Weitere Weisungen sind in Textform an
   `[AUSZUFÜLLEN: Weisungsberechtigte/Kontakt]` zu richten.
3. Hält der Auftragsverarbeiter eine Weisung für **datenschutzrechtswidrig**, informiert er den
   Verantwortlichen unverzüglich (Art. 28 Abs. 3 S. 3).

---

## 5. Vertraulichkeit (Art. 28 Abs. 3 lit. b, Art. 29, Art. 32 Abs. 4)

1. Der Auftragsverarbeiter setzt zur Verarbeitung nur Personen ein, die zur **Vertraulichkeit verpflichtet**
   sind oder einer angemessenen gesetzlichen Verschwiegenheitspflicht unterliegen.
2. Die zur Verarbeitung befugten Personen sind auf das **Vertraulichkeitsgebot** verpflichtet und in den
   einschlägigen Datenschutzbestimmungen unterwiesen. `[AUSZUFÜLLEN: Nachweis Verpflichtungserklärungen]`
3. Die Vertraulichkeit wirkt über das Vertragsende hinaus fort.

---

## 6. Technisch-organisatorische Maßnahmen (Art. 28 Abs. 3 lit. c, Art. 32)

1. Der Auftragsverarbeiter unterhält die in **Anlage 2 (`docs/TOM.md`)** dokumentierten technisch-
   organisatorischen Maßnahmen und stellt so ein dem Risiko angemessenes Schutzniveau sicher.
2. Die TOMs können im Laufe des Vertrags fortentwickelt werden; das vereinbarte Schutzniveau darf dabei
   **nicht unterschritten** werden. Wesentliche Änderungen werden dokumentiert.
3. Kern-Garantien (Detail in `docs/TOM.md` / `infra/Datenfluss-AVV.md` §5): EU-Datenresidenz
   (Germany West Central), Verschlüsselung in Transit (TLS 1.2+) und at Rest, Key Vault + RBAC,
   Least-Privilege Managed Identity, **kein Mail-Inhalt in Logs** (nur Korrelations-ID), Log-Retention
   30 Tage, No-Auto-Send technisch erzwungen, KI-Kennzeichnung.

---

## 7. Unterauftragsverarbeiter (Art. 28 Abs. 2 und Abs. 4)

### 7.1 Genehmigung
Der Verantwortliche erteilt die **allgemeine Genehmigung** zum Einsatz der unten gelisteten
Unterauftragsverarbeiter. Der Auftragsverarbeiter informiert den Verantwortlichen über **beabsichtigte
Änderungen** (Hinzuziehung/Ersetzung) rechtzeitig vorab; der Verantwortliche kann innerhalb von
`[AUSZUFÜLLEN: Frist, z. B. 14 Tagen]` aus wichtigem Datenschutzgrund **widersprechen**.
Alternativ kann eine **spezifische Einzelgenehmigung** vereinbart werden `[AUSZUFÜLLEN: Modell wählen]`.

### 7.2 Genehmigte Unterauftragsverarbeiter (Stand 2026-07-15)
Deckungsgleich mit `infra/Datenfluss-AVV.md` §2:

| Nr. | Unterauftragsverarbeiter | Rolle / Leistung | Region | Vertragsgrundlage / Status |
|---|---|---|---|---|
| U1 | **Microsoft Azure** (Microsoft Ireland/Corp.) | Hosting-Plattform: Function App, Storage, Key Vault, App Insights/Log Analytics **sowie** Azure AI Foundry als Modell-Plattform | **Germany West Central (EU)** | Microsoft-Online-Services-DPA / Azure-DPA besteht; EU-Region gewählt |
| U2 | **Mistral AI** (FR) | LLM-Modell **Mistral-Large-3**, bereitgestellt **als Sub-Sub-Verarbeiter über Azure AI Foundry** (DataZone) — kein eigenständiger externer Dienst | **Germany West Central (EU, Azure DataZone)** | EU-Anbieter (FR) innerhalb der Azure-DPA-/Foundry-Kette; **kein US-Transfer** |

**AVV-/Verarbeitungskette (EU-Modus):**
Verantwortlicher → **EmailAssistant** (Auftragsverarbeiter) → **Microsoft Azure** (Unterauftragsverarbeiter,
Hosting + Foundry-Plattform) → **Mistral AI** (Sub-Sub-Verarbeiter, Modell-Bereitstellung über Azure AI
Foundry, FR/EU). Es entsteht **keine** eigenständige Vertragsbeziehung mit Mistral AI außerhalb der
Azure-Foundry-Kette; Mistral wird ausschließlich als in Azure AI Foundry eingebettetes Modell (DataZone GWC)
aufgerufen.

### 7.3 US-Anthropic-Fallback — im Pilot deaktiviert
> ⚠️ Die Software kann technisch per App-Setting (`AI_PROVIDER=anthropic`) auf einen **US-basierten
> LLM-Provider (Anthropic, `api.anthropic.com`)** umgeschaltet werden. Dieser Pfad bedeutet einen
> **Drittlandtransfer (USA)** von Mail-Inhalten und ist **nur zulässig mit SCC (Standardvertragsklauseln)
> + dokumentiertem Transfer-Impact-Assessment (TIA)**. AVV-Status hierfür: **OFFEN** (siehe
> `infra/Datenfluss-AVV.md` §2 und `docs/Pilot-Restliste.md` E3).
> **Für den Pilot ist dieser Fallback DEAKTIVIERT (EU-only, `AI_PROVIDER=azure_ai_inference`).**
> Eine Aktivierung bedarf einer **gesonderten Weisung** des Verantwortlichen sowie SCC + TIA.
> `[AUSZUFÜLLEN: falls jemals aktiviert — SCC-Fassung, TIA-Datum, Genehmigung DSB]`

### 7.4 Vertragspflichten in der Kette
Der Auftragsverarbeiter verpflichtet jeden Unterauftragsverarbeiter durch Vertrag auf **im Wesentlichen
gleiche** Datenschutzpflichten wie in diesem AVV (Art. 28 Abs. 4). Für Azure/Mistral erfolgt dies über die
**Microsoft-Online-Services-DPA / Azure-DPA** einschließlich der darin enthaltenen Standardvertragsklauseln.

---

## 8. Unterstützung des Verantwortlichen bei Betroffenenrechten (Art. 28 Abs. 3 lit. e)

1. Der Auftragsverarbeiter unterstützt den Verantwortlichen durch geeignete technische und organisatorische
   Maßnahmen bei der Erfüllung von **Betroffenenrechten** (Art. 12–23 DSGVO: Auskunft, Berichtigung,
   Löschung, Einschränkung, Datenübertragbarkeit, Widerspruch).
2. **Erleichternde Faktoren aus der Architektur:** Mail-Inhalte werden **nicht persistiert** (transiente
   Verarbeitung), sodass sie beim Auftragsverarbeiter regelmäßig nicht zur Auskunft/Löschung vorliegen.
   Das anonymisierte Schreibstil-Profil und die Signatur (App-Einstellung) sind durch den Nutzer
   löschbar/rücksetzbar (siehe `docs/DSFA-Entwurf.md` §1.6, R9).
3. Wendet sich eine betroffene Person direkt an den Auftragsverarbeiter, leitet er das Anliegen unverzüglich
   an den Verantwortlichen weiter. `[AUSZUFÜLLEN: konkreter Prozess/Fristen/Kontakt beim Verantwortlichen]`

---

## 9. Unterstützung bei weiteren Pflichten (Art. 28 Abs. 3 lit. f, Art. 32–36)

Der Auftragsverarbeiter unterstützt den Verantwortlichen — unter Berücksichtigung der Art der Verarbeitung
und der ihm verfügbaren Informationen — bei:
- der Sicherheit der Verarbeitung (Art. 32; siehe `docs/TOM.md`),
- der Meldung von Datenschutzverletzungen (Art. 33/34; siehe Ziffer 10),
- der Datenschutz-Folgenabschätzung und ggf. vorherigen Konsultation (Art. 35/36; Entwurf liegt vor:
  `docs/DSFA-Entwurf.md`).

---

## 10. Meldung von Datenschutzverletzungen (Art. 33 Abs. 2)

1. Der Auftragsverarbeiter meldet dem Verantwortlichen **jede** ihm bekannt gewordene Verletzung des
   Schutzes personenbezogener Daten **unverzüglich**, spätestens innerhalb von `[AUSZUFÜLLEN: z. B. 24/48
   Stunden]` nach Bekanntwerden, damit der Verantwortliche seine 72-Stunden-Meldefrist (Art. 33 Abs. 1)
   einhalten kann.
2. Die Meldung enthält, soweit verfügbar: Art der Verletzung, betroffene Datenkategorien und Personengruppen,
   voraussichtliche Folgen, ergriffene/vorgeschlagene Gegenmaßnahmen sowie Kontaktstelle.
3. Meldeweg / Kontakt: `[AUSZUFÜLLEN]`.

---

## 11. Löschung und Rückgabe nach Vertragsende (Art. 28 Abs. 3 lit. g)

1. Nach Abschluss der Erbringung der Verarbeitungsleistungen **löscht** der Auftragsverarbeiter nach Wahl
   des Verantwortlichen alle personenbezogenen Daten oder **gibt sie zurück** und löscht vorhandene Kopien,
   sofern keine gesetzliche Aufbewahrungspflicht besteht.
2. **Architekturbedingt:** Mail-Inhalte werden ohnehin nur transient verarbeitet und nicht dauerhaft
   gespeichert. Zu löschen/rückzugeben sind daher insbesondere: das anonymisierte Schreibstil-Profil +
   Signatur (Azure Table Storage, EU), Freigabe-/Audit-Protokoll (**hash-only**, kein Klartext) sowie
   Telemetrie (ohne Inhalt, Retention 30 Tage; siehe `docs/TOM.md`, `infra/Datenfluss-AVV.md` §4).
3. Konkrete Löschfristen/-verfahren und Rückgabeformat: `[AUSZUFÜLLEN: Löschkonzept des Verantwortlichen]`.

---

## 12. Nachweise und Audits (Art. 28 Abs. 3 lit. h)

1. Der Auftragsverarbeiter stellt dem Verantwortlichen alle erforderlichen Informationen zum Nachweis der
   Einhaltung der Pflichten aus Art. 28 zur Verfügung, insbesondere die **TOM-Dokumentation** (`docs/TOM.md`),
   den **Datenfluss-Nachweis** (`infra/Datenfluss-AVV.md`) sowie die für Azure/Mistral verfügbaren
   Zertifizierungen/Prüfberichte der Unterauftragsverarbeiter (z. B. Microsoft-ISO-27001/SOC-Berichte)
   `[AUSZUFÜLLEN: verfügbare Nachweise/Zertifikate beifügen]`.
2. Der Auftragsverarbeiter ermöglicht und unterstützt **Überprüfungen/Audits** durch den Verantwortlichen
   oder einen von ihm beauftragten Prüfer. Modalitäten (Ankündigungsfrist, Häufigkeit, Kostentragung,
   Geheimhaltung): `[AUSZUFÜLLEN]`.
3. Ein **externes Sicherheitsreview/Pen-Test** ist als Pilot-Restpunkt offen (siehe `docs/Pilot-Restliste.md`
   E7; `docs/DSFA-Entwurf.md` §4).

---

## 13. Haftung `[AUSZUFÜLLEN]`

Die Haftung der Parteien richtet sich nach Art. 82 DSGVO und den Regelungen des Hauptvertrags. Eine
etwaige Haftungsbegrenzung, Freistellung im Innenverhältnis und Versicherungsanforderungen sind
vertrags-/unternehmensspezifisch zu vereinbaren: `[AUSZUFÜLLEN durch Justiziar]`.

---

## 14. Schlussbestimmungen

1. **Rangfolge:** Bei Widersprüchen gehen die Regelungen dieses AVV den Regelungen des Hauptvertrags in
   Datenschutzfragen vor. `[AUSZUFÜLLEN: bestätigen]`
2. **Anlagen** (Bestandteil dieses AVV):
   - Anlage 1: Datenfluss & Subverarbeiter-Kette → `infra/Datenfluss-AVV.md`
   - Anlage 2: Technisch-organisatorische Maßnahmen (Art. 32) → `docs/TOM.md`
   - Anlage 3: Datenschutz-Folgenabschätzung (Entwurf) → `docs/DSFA-Entwurf.md`
3. **Änderungen** bedürfen der Textform.
4. Sollte eine Bestimmung unwirksam sein, bleibt der Vertrag im Übrigen wirksam (salvatorische Klausel).

---

## 15. Unterschriften `[AUSZUFÜLLEN]`

| Rolle | Person/Stelle | Ort, Datum | Unterschrift |
|---|---|---|---|
| Verantwortlicher (einsetzender Betrieb) | `[…]` | | |
| Auftragsverarbeiter (Anbieter EmailAssistant) | `[…]` | | |

**Review-Turnus:** Diese Vorlage bei jeder wesentlichen Änderung aktualisieren (neuer/geänderter
Subverarbeiter, Provider-Wechsel, Scharfschalten der Schritte D/E/F). Konsistenz mit `docs/DSFA-Entwurf.md`
und `docs/TOM.md` wahren. Nächste Prüfung: `[Datum]`.
