# 🥊 Wettbewerbsanalyse: HalloPetra (E-Mail-Funktion) vs. EmailAssistant

**Stand: 2026-07-15** · Quellen: hallopetra.de (Produkt/Funktionen), YouTube „NIE WIEDER Postfach-Chaos",
Fachpresse (Handwerksblatt, bau.bi). Fokus: **E-Mail-Beantwortung**.

## Was HalloPetra ist
„Petra" = KI-Bürokraft für Handwerksbetriebe (1–50 MA): nimmt **Telefonate** 24/7 an, **liest das
E-Mail-Postfach mit**, sortiert nach Dringlichkeit, **beantwortet Standardfragen direkt** und legt für
komplexere Mails **fertige Entwürfe** bereit („Du klickst nur noch Senden"). Benachrichtigung via
**WhatsApp**, **22+ ERP-/Branchensoftware-Integrationen** (TAIFUN, OneQrew, SYKASOFT …), lernende
Wissensbasis. Hosting Frankfurt, AVV im Onboarding, „EU-AI-Act-ready". Preise: 99/199/499 €/Monat.

## Wo HalloPetra aktuell BESSER ist (E-Mail-Fokus)

| # | Feature (HalloPetra) | Unser Stand | Einordnung |
|---|---|---|---|
| 1 | **Proaktive Verarbeitung des GESAMTEN Posteingangs** („liest dein Postfach mit") — arbeitet im Hintergrund, ohne dass der Nutzer eine Mail öffnet | Wir verarbeiten nur die **aktuell geöffnete** Mail on-demand (Task-Pane). Unsere server-seitige Pipeline (T9, Graph-Webhook + Queue-Worker) ist GEBAUT, aber gated (DSFA/E2, Consent/E4) und macht bisher NUR Kategorisierung | Größte Funktionslücke; Baustein existiert, Ausbau auf Entwürfe fehlt |
| 2 | **Fertige Entwürfe liegen bereit, bevor man die Mail öffnet** („schreibt Entwürfe für die schwierigeren … nur noch Senden klicken") | Entwurf entsteht erst auf Klick, mit LLM-Wartezeit (Sekunden) | Folge von #1: Vorab-Entwürfe wären als Outlook-**Drafts** ablegbar (Graph `createReply`), 4-Augen bliebe gewahrt (Senden bleibt beim Menschen) |
| 3 | **Auto-Versand bei Standardfragen** („beantwortet Standard-Fragen direkt") | Bewusst NICHT vorhanden — **No-Auto-Send ist unsere Invariante** (jede Antwort geht über den Send-Klick des Nutzers) | Feature-Vorsprung, aber Compliance-Trade-off; für uns allenfalls später als opt-in je Kategorie mit BR/DSFA-Freigabe denkbar |
| 4 | **Dringlichkeits-Triage + konsolidiertes Posteingangs-Dashboard** (alle Mails mit Bewertung + Antwortvorschlag in einer Ansicht) | Kategorie-/Dringlichkeits-Badge nur pro geöffneter Mail; keine Postfach-Übersicht | Unsere 9 KI-Kategorien + Server-Triage sind die Vorstufe; Dashboard-UI fehlt |
| 5 | **Lernende Wissensbasis** („baut eine Wissensbasis auf und lernt mit jeder Anfrage") | Statische `wissensbasis.txt` (Deploy-Datei/`KNOWLEDGE_PATH`), kein Editor-UI, kein Lern-Loop | Realer Rückstand: weder Pflege-UI noch Feedback-Schleife aus gesendeten Antworten |
| 6 | **WhatsApp-Benachrichtigung** bei dringenden Mails (Außendienst!) | Keine Benachrichtigungen außerhalb Outlooks | Für die Handwerks-Zielgruppe (Monteur auf der Baustelle) ein echter Praxisvorteil |
| 7 | **Multikanal: Telefon + E-Mail (+ Website)** — 24/7-Anrufannahme, Qualifizierung, 5-Sekunden-Brief vor Weiterleitung; Kanäle teilen Kontext | Nur E-Mail | Anderes Produktversprechen („Bürokraft" vs. „E-Mail-Assistent"); relevant fürs Pitch-Umfeld |
| 8 | **22+ ERP-/Branchensoftware-Integrationen** (Mail → Vorgang/Auftrag in TAIFUN, OneQrew, SYKASOFT …) | Nur Microsoft To Do (live) + Planner (gebaut, E5/E6-gated) | Für Handwerksbetriebe mit ERP ein Kaufargument; bei uns nicht auf der Roadmap |
| 9 | **Marktreifes Packaging**: Preise (99/199/499 €), Onboarding inkl. AVV, Branchenseiten (SHK …), Vertrieb | Pilot-Phase: kein Pricing, kein Self-Service-Onboarding; AVV/DSFA offen (E2/E3) | Reifegrad-, kein Technik-Thema |

## Wo WIR vorn liegen (Kurzfassung, zur Einordnung)
- **Tiefe Outlook-Integration:** Entwurf öffnet direkt im echten Antwortfenster; KI-Kategorien landen als
  echte Outlook-Kategorien im Postfach; To-Do-Anlage in M365 — Petra ist primär eine eigene Oberfläche daneben.
- **Persönlicher Schreibstil + echte Signatur:** Stilprofil per Ein-Klick aus den eigenen gesendeten Mails
  (client-seitig anonymisiert), Signatur verbatim — Petra schreibt generischer.
- **Technisch erzwungenes Vier-Augen-Prinzip** mit hash-only-Audit statt nur „Freigabe-Klick als UX".
- **Kontrollierbare EU-Engine** (Mistral/Foundry GWC, Provider-Switch, Key Vault, fail-closed-Guards) und
  offengelegte Compliance-Gates — Petra macht dazu nur Marketing-Aussagen („EU-AI-Act-ready").

## Ableitung für unsere Roadmap (Kandidaten, nach Pilot-Gates)
1. **T9-Ausbau:** Server-Pipeline von „kategorisieren" auf „**Entwurf als Outlook-Draft vorbereiten**"
   erweitern (Graph `createReply` + Draft speichern; No-Auto-Send bleibt: Senden = Mensch). Deckt #1+#2.
2. **Wissensbasis-Pflege** im Add-in (Einstellungen: KB ansehen/ergänzen) + optionaler Lern-Loop aus
   freigegebenen Antworten (DSGVO-geprüft). Deckt #5.
3. **Benachrichtigungskanal** für Dringendes (erst Teams/Actionable Mail statt WhatsApp — bleibt im
   M365-Vertrauensraum). Deckt #6 teilweise.
4. Posteingangs-Übersicht („Heute wichtig") als eigener Pane-Bereich. Deckt #4.
