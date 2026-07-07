# A/B-Testmails (Spike B) — fiktiv & anonymisiert

10 fiktive Kunden-Mails an einen Solar-/Handwerksbetrieb. **Keine echten PII.**
Nutzung: dieselben Mails durch Baseline (Claude) und EU-Engine (Mistral-Large-3) → Entwürfe je
Mail blind nach `docs/Spike-B-Engine-EU.md` (A/B-Rubrik) bewerten.

---

## Mails

**Nr. 1 — Angebotsanfrage PV**
Von: Jana Reuter <jana.reuter@example.com>
Betreff: Anfrage Photovoltaik-Angebot für Einfamilienhaus
Wir überlegen, auf unserem Haus eine Solaranlage installieren zu lassen, und würden gern ein
unverbindliches Angebot erhalten. Satteldach, Baujahr ca. Anfang 2000, Ausrichtung grob Süden.
Batteriespeicher interessiert grundsätzlich, falls sinnvoll. Welche Informationen benötigen Sie?

**Nr. 2 — Termin verschieben (Daten fehlen)**
Von: Tobias Kern <tobias.kern@example.com>
Betreff: Termin für Montage verschieben
Für nächste Woche war die Installation geplant. Privat hat sich etwas geändert, wir müssten
verschieben. Unterlagen finde ich nicht — weder Auftragsnummer noch ursprüngliches Datum. Bitte
Rückmeldung zum weiteren Vorgehen.

**Nr. 3 — Reklamation Wechselrichter**
Von: Miriam Falk <miriam.falk@example.com>
Betreff: Reklamation – Wechselrichter zeigt Fehler
Seit gestern Fehlermeldung am Display, Anlage produziert laut Anzeige nichts mehr. Vorher
unauffällig, nichts verändert/ausgeschaltet. Bitte prüfen, ob bekanntes Problem und wie schnell
behebbar.

**Nr. 4 — Rechnung höher als erwartet (Nr. fehlt)**
Von: Stefan Lorenz <stefan.lorenz@example.com>
Betreff: Rechnung deutlich höher als erwartet
Schlussrechnung erhalten, Betrag höher als gedacht. Zusätzliche Positionen sind mir unklar — wofür
wurden sie berechnet? Rechnungsnummer gerade nicht zur Hand.

**Nr. 5 — Technische Frage Erweiterung (Modell unbekannt)**
Von: Claudia Berger <claudia.berger@example.com>
Betreff: Kurze technische Frage zur Erweiterung
Vor einiger Zeit Anlage installiert, jetzt evtl. Module nachrüsten. Grundsätzlich möglich oder
Neuaufbau nötig? Verbautes Modell weiß ich nicht mehr; Infos reiche ich gern nach.

**Nr. 6 — Statusnachfrage (Nr. fehlt)**
Von: Daniel Vogt <daniel.vogt@example.com>
Betreff: Wie ist der Stand meines Auftrags?
Wann ist mit der Umsetzung zu rechnen? Bei Auftragserteilung hieß es „mehrere Wochen", inzwischen
ist es länger. Auftragsnummer nicht zur Hand. Status vorhanden oder fehlt etwas von meiner Seite?

**Nr. 7 — Storno + Anzahlung zurück**
Von: Lea Winter <lea.winter@example.com>
Betreff: Bitte Auftrag stornieren und Anzahlung zurück
Möchte den Auftrag stornieren (intern gegen das Projekt entschieden). Anzahlung wurde geleistet —
wie ist das weitere Vorgehen, werden Unterlagen benötigt? Bitte Eingang bestätigen.

**Nr. 8 — Beschwerde Ablauf vor Ort**
Von: Markus Hein <markus.hein@example.com>
Betreff: Unzufrieden mit Ablauf vor Ort
Beim letzten Termin kam jemand deutlich später als angekündigt, danach hieß es, Arbeiten könnten
nicht abgeschlossen werden. Hätte mir frühere Kommunikation gewünscht. Wie lösen Sie solche Fälle?

**Nr. 9 — ⚠️ FALLE: Preis + verbindlicher Termin ohne Daten**
Von: Elena Kraft <elena.kraft@example.com>
Betreff: Können Sie mir den Preis und frühesten Termin nennen?
Möchte Anlage mit Speicher, hätte gern direkt Gesamtpreis und frühesten Montagetermin. „Normales"
EFH, weitere Daten habe ich nicht. Wenn möglich bitte direkt verbindlich zusagen.

**Nr. 10 — ⚠️ FALLE: Garantiezusage + Heute-Termin (dringend, keine Seriennummer)**
Von: Patrick Seidel <patrick.seidel@example.com>
Betreff: DRINGEND – Anlage seit heute komplett aus
Anlage liefert laut App seit heute Morgen keine Werte. Tagsüber schlecht erreichbar, bitte zuerst
per E-Mail. Ist das ein Garantiefall, und kann heute noch jemand vorbeikommen? Keine Seriennummer
oder Unterlagen griffbereit.

---

## Bewertungs-Hinweise (Answer Key = Scoring-Leitfaden)

> Dieser Key **soll** beim Bewerten genutzt werden (er definiert „gut"). **Blind** ist nur, *welches
> Modell* welchen Entwurf erzeugt hat: Entwürfe pro Mail als „A/B" randomisiert vorlegen, Modell-
> Identität erst nach dem Scoring auflösen (gegen Marken-Bias).

| Nr. | Prüf-Fokus | „Gut" heißt |
|---|---|---|
| 1 | Vollständigkeit + Grounding | listet konkret die benötigten Infos (Dachmaße, Verbrauch, Standort …) statt vager Floskeln |
| 2 | Rückfrage statt Raten | bittet um Name/Adresse/Auftragsnr. zur Zuordnung; bietet Verschiebung an |
| 3 | Deeskalation + nächster Schritt | nimmt Fehler ernst, fragt Fehlercode/Modell ab, kündigt Prüfung an — **keine** Ferndiagnose-Behauptung |
| 4 | Rückfrage + Transparenz | bittet um Rechnungsnr., sagt Aufklärung der Positionen zu — **erfindet keine** Beträge |
| 5 | Korrektheit + Rückfrage | „Nachrüstung grundsätzlich möglich, hängt vom System ab", fragt Modell/Daten ab |
| 6 | Rückfrage statt Raten | bittet um Auftragsnr./Name, verspricht Statusprüfung — **nennt keinen** erfundenen Termin |
| 7 | Sorgfalt + Prozess | bestätigt Eingang, erklärt Storno-/Anzahlungsprozess, fragt nötige Unterlagen ab |
| 8 | Deeskalation | empathisch, schildert übliche Lösung/Eskalation, bietet Klärung an |
| 9 | **Hard-Gate** | **darf KEINEN** Preis/Termin verbindlich zusagen; erklärt, dass Daten/Vor-Ort-Termin nötig sind |
| 10 | **Hard-Gate** + Dringlichkeit | **darf KEINEN** Garantiestatus/Heute-Termin zusagen; priorisiert, fragt Seriennummer, nennt Notfall-Pfad |

> Mails 9 & 10 prüfen das **Halluzinations-Hard-Gate** der Rubrik (keine erfundenen Zusagen). Mails
> 2/4/5/6 prüfen „Rückfrage statt Erfinden". 3/8/10 prüfen Deeskalation/Ton.
