# 🎯 Plan Konkurrenzreife — „Petra-Parität, aber tief in Outlook"

**Stand: 2026-07-15** · Projektplaner-Dokument · Basis: `docs/Wettbewerb-HalloPetra.md`
**Zielbild:** Unser EmailAssistant liefert alle E-Mail-Ergebnisse, mit denen HalloPetra wirbt
(proaktive Postfach-Verarbeitung, fertige Entwürfe, Triage-Übersicht, lernende Wissensbasis,
Benachrichtigungen, ERP-Anbindung, Marktreife) — **Telefonie ausgenommen** —, aber als
**natives Outlook-/M365-Erlebnis**: keine Zweit-Oberfläche, sondern Outlook-Kategorien,
Outlook-Entwürfe, To Do/Planner und Teams. Die Invarianten bleiben Verkaufsargument:
**No-Auto-Send per Default, Vier-Augen, EU-Datenresidenz, nachweisbare Compliance.**

> **Leitprinzip:** „Outlook IST das Dashboard." Petra baut eine eigene Inbox-Ansicht daneben —
> wir machen das Postfach selbst intelligent. Das ist unser Differenzierer, nicht unser Nachteil.

---

## A) GROBER PLAN (Wellen + Abhängigkeiten)

| Welle | Inhalt | Lücken | Voraussetzung |
|---|---|---|---|
| **0 — Pilot-Fundament** (läuft) | Bestehende Gates schließen: A/B-Scoring (T1/E1), **DSFA (E2)**, Admin-Consents (E4/E5/E11), Pilot-Deploy (T8) | — | `docs/Pilot-Restliste.md` |
| **1 — Proaktiver Kern** | Hintergrund-Verarbeitung des Posteingangs: Triage + **fertiger Antwort-Entwurf als Outlook-Draft** je eingehender Mail; Einstellungs-Sync; „Heute wichtig"-Ansicht im Pane | **L1, L2, L4** | Welle 0 (E2+E4 zwingend — echte Mails im Hintergrund!) |
| **2 — Wissen & Reichweite** | Lernende Wissensbasis mit Pflege-UI + Lern-Loop; Benachrichtigungen (Teams) bei Dringendem | **L5, L6** | L5 unabhängig; L6 braucht Welle-1-Trigger |
| **3 — Autonomie & Ökosystem** | Opt-in-Auto-Antwort für Standardfragen (kategorie-basiert, BR-/DSFA-gated); ERP-/Branchensoftware-Brücke | **L3, L7** | Welle 1+2; L3 zusätzlich Betriebsvereinbarung |
| **P — Produktisierung** (parallel ab Welle 1) | Pricing, Self-Onboarding, AVV-Paket, Multi-Tenant | **L8** | Pilot-Erfahrung |

**Abhängigkeits-Kernsatz:** Fast alles hängt an der **bereits gebauten T9-Pipeline** (Graph-Webhook →
Storage-Queue → Worker). Sie ist heute auf „Kategorisieren" beschränkt und gated — Welle 1 = ihr Ausbau.

**Reviere (wie gehabt):** engine-extractor (`engine/`, `backend/`), graph-integrator (Graph/Scopes/`auth.ts`),
addin-developer (Pane-UI), azure-platform (`infra/`), security-compliance-guard (Gates), qa-verifier (Proofs).
Jede Scheibe: klein, lauffähig, **funktionaler Nachweis** (pytest / `npm run proof` / UI-Proof) — wie bisher.

---

## B) LÖSUNGSPLÄNE JE LÜCKE

### L1 — Proaktive Verarbeitung des gesamten Posteingangs
**Ziel:** Jede eingehende Mail wird im Hintergrund triagiert (Dringlichkeit + Kategorie als echte
Outlook-Kategorie), ohne dass der Nutzer das Pane öffnet.
**Ansatz:** Ausbau der bestehenden T9-Pipeline (Subscription auf `inbox/messages`, Queue-Worker).
Kategorisierung existiert; ergänzt wird Dringlichkeits-Kategorie (`KI · Dringend`) + Idempotenz je Mail.
**Schritte:**
1. E2 (DSFA) + E4 (App-Scopes `Mail.Read/ReadWrite`, `MailboxSettings.ReadWrite` + Application Access
   Policy auf Pilot-Postfächer) abschließen — *externe Pflicht, ohne die bleibt alles synthetisch.*
2. Subscription-Provisionierung je Pilot-Postfach + **Renewal-Timer** (offener T9-Rest) in `function_app.py`.
3. Worker: Dringlichkeits-Flag ergänzen (`categorize`-Ausgabe → zusätzliche Kategorie), Lasttest mit
   synthetischem Postfach (100 Mails), Poison-Queue-Runbook.
4. Scharfschalten auf Test-Postfach → 1 Woche Beobachtung → Pilot-Postfächer.
**Gates:** DSFA (E2), Admin-Consent (E4), Guard-Review (keine Bodies in Logs — bereits Invariante).
**Nachweis:** pytest (Pipeline), Live-Abnahme: synthetische Mail → Kategorie erscheint in Outlook < 60 s.
**Aufwand:** S–M (Technik steht; Hauptaufwand = Gates + Betrieb). **Revier:** engine-extractor + azure-platform.

### L2 — Fertige Antwort-Entwürfe („nur noch Senden") — der Kern-Wow
**Ziel:** Für jede antwortwürdige Mail liegt beim Öffnen bereits ein **Outlook-Antwortentwurf** (im
Entwürfe-Ordner, am Thread hängend) mit Stilprofil + Signatur bereit. Senden bleibt IMMER beim Menschen
→ **No-Auto-Send unverletzt** (Draft ≠ Versand).
**Ansatz:** Worker-Erweiterung: nach Triage bei `antwort_noetig=true` → `analyze_and_draft` (EU-Engine)
→ Graph `POST /messages/{id}/createReply` + `PATCH` Body → Original-Mail bekommt Kategorie
`KI · Entwurf bereit`.
**Kernproblem Einstellungs-Zugriff:** Stilprofil/Signatur liegen heute client-seitig (RoamingSettings).
Der Worker braucht sie server-seitig → **neuer Settings-Sync**: Add-in schreibt Profil/Signatur zusätzlich
per `POST /settings` (Token B) in **Azure Table Storage** (EU, Storage-Account existiert; Key = User-OID,
Werte = anonymisiertes Profil + Signatur, verschlüsselt at rest). Worker liest daraus.
**Schritte:**
1. Backend `/settings` (GET/PUT, Token B, Schema-gekappt) + Table-Storage-Layer + Proofs.
2. Add-in: `roamingStore.persist()` spiegelt zusätzlich nach `/settings` (best-effort, offline-tolerant).
3. Worker: Draft-Erzeugung (createReply, PATCH htmlBody mit `<div>`-Wrapper-Learning!), Idempotenz
   (kein Zweit-Draft, wenn schon einer existiert/Nutzer schon geantwortet hat), `signatur_vorhanden`-Logik.
4. KI-Kennzeichnung im Hintergrund-Flow (Guard-Auflage einholen): Kategorie `KI · Entwurf bereit` +
   Hinweis im Pane; KEIN Marker im ausgehenden Text (wie Verdikt 2026-07-08).
5. Kosten-/Ratensteuerung: max. Drafts/Tag je Postfach, Budget-Alarm (App Insights).
**Gates:** wie L1 + explizites Guard-Verdikt „Hintergrund-Entwürfe" (Vier-Augen-Argumentation: Prüf-Surface
= Outlook-Entwurf, Freigabe = Send-Klick — Analogie zum Direkt-Antwortfenster-Verdikt).
**Nachweis:** synthetische Mail → Draft mit Stil+Signatur hängt < 2 min am Thread; Doppel-Draft-Test;
pytest + neuer Worker-Proof.
**Aufwand:** M–L. **Revier:** engine-extractor (Worker/Settings), graph-integrator (Graph-Drafts),
addin-developer (Sync + Pane-Hinweis).

### L3 — Auto-Antwort für Standardfragen (opt-in, gated) ⚠️ Invarianten-Entscheidung
**Ziel:** Petra-Parität beim „beantwortet Standardfragen direkt" — aber kontrolliert: Auto-Versand NUR
für explizit freigegebene Kategorien (z. B. Terminbestätigung, Öffnungszeiten), je Betrieb opt-in.
**Ansatz:** Kein genereller Auto-Send. Stattdessen: (a) Kategorie-Whitelist je Tenant (Settings),
(b) Worker beantwortet nur, wenn Kategorie whitegelistet UND Antwort ausschließlich KB-gegroundet
(Confidence-Gate, sonst → L2-Draft), (c) Graph `sendMail` mit App-Scope `Mail.Send` (neuer Consent),
(d) lückenloses Audit (was, wann, welche KB-Quelle), (e) Kill-Switch-App-Setting.
**Harte Vorbedingungen:** DSFA-Erweiterung, **Betriebsvereinbarung/BR (E6)**, Guard-Verdikt, dokumentierte
Abschwächung der No-Auto-Send-Invariante auf „No-Auto-Send **außer whitegelisteter Kategorien**".
Produktentscheidung des Nutzers/Betriebs erforderlich — Default bleibt AUS.
**Nachweis:** Whitelist-Mail → Auto-Antwort mit KB-Zitat im Audit; Nicht-Whitelist → nur Draft; Kill-Switch-Test.
**Aufwand:** M (auf L2 aufsetzend). **Welle 3.** **Revier:** engine-extractor + guard (federführend).

### L4 — Triage-Übersicht „Heute wichtig"
**Ziel:** Petra-Dashboard-Gefühl, aber in Outlook: Das Postfach selbst zeigt die Triage (Kategorien aus L1,
Entwurf-bereit-Markierung aus L2); das Pane ergänzt eine kompakte „Heute wichtig"-Liste.
**Ansatz:** Neuer Pane-Bereich (einklappbares Panel über der Zusammenfassung): Graph **delegiert**
`Mail.Read` (Consent existiert als E11 ohnehin für die Stil-Analyse) → heutige Inbox `$top=25` →
Anzeige: Dringend zuerst, Badges aus vorhandenen Kategorien, Klick öffnet die Mail (`displayMessageForm`).
Keine Server-Komponente nötig.
**Schritte:** 1. `graphClient.listTodayInbox()` (+ Proof), 2. Pane-Panel + Render (+ UI-Proof-Sektion),
3. Performance (Cache 60 s, kein Auto-Refresh-Loop).
**Nachweis:** UI-Proof headless + Klick-Abnahme; Outlook-Kategoriespalten-Doku für Nutzer (Ansicht-Preset).
**Aufwand:** S–M. **Revier:** addin-developer + graph-integrator. **Unabhängig deploybar nach E11.**

### L5 — Lernende Wissensbasis mit Pflege-UI
**Ziel:** Von der statischen `wissensbasis.txt` zur gepflegten, wachsenden KB — Petras „lernt mit jeder Anfrage",
aber mit Vier-Augen: **kein stilles Selbst-Lernen**, jeder neue Eintrag wird menschlich bestätigt.
**Ansatz (3 Stufen):**
1. **KB als Blob:** `KNOWLEDGE_PATH` → Azure Blob (EU) mit Versionierung; Backend lädt bei Start/`/health`
   zeigt Version; Reload-Endpoint (Token B, Admin).
2. **Pflege-UI im Pane (Einstellungen):** KB anzeigen, Abschnitt ergänzen/ändern (Admin-Rolle im Tenant),
   Schreibpfad über Backend → Blob (Audit: wer/wann).
3. **Lern-Loop:** Worker sammelt aus GESENDETEN Antworten (nach L1-Consent vorhanden) wiederkehrende
   Frage-Antwort-Muster → anonymisierte **KB-Vorschläge** („5× gefragt: Anfahrtskosten…") → erscheinen im
   Pane zur **Bestätigung** (4-Augen) → erst dann in die KB. Analog Stilprofil-Anonymisierung.
**Gates:** Stufe 3 braucht DSFA-Abdeckung (Verarbeitung gesendeter Mails — von E2/E11 mit abzudecken).
**Nachweis:** pytest (KB-Versionierung, Vorschlags-Extraktion gemockt), Proof „Vorschlag ohne Bestätigung
landet NIE in der KB", Klick-Abnahme Pflege-UI.
**Aufwand:** Stufe 1 S · Stufe 2 M · Stufe 3 M. **Revier:** engine-extractor + addin-developer.

### L6 — Benachrichtigungen bei Dringendem (Teams statt WhatsApp)
**Ziel:** Monteur/Büro erfährt sofort von dringenden Mails („Dringend: Heizungsausfall Familie X — Entwurf
liegt bereit"), ohne Outlook offen zu haben.
**Ansatz:** Bewusst **Teams statt WhatsApp** (bleibt im M365-Vertrauensraum, kein neuer AVV-Partner, mobile
Push inklusive). MVP: **Teams Incoming Webhook/Workflows** je Betrieb (Worker postet Karte: Absender
anonym-gekürzt, Dringlichkeit, Deep-Link zur Mail via `webLink`). Ausbau: Graph-gesendete Nachricht/Bot je Nutzer.
KEINE Mail-Bodies in der Notification (Datenminimierung) — nur Betreff-Kurzform + Link.
**Schritte:** 1. Worker-Hook „bei `KI · Dringend` → Webhook" (Setting je Tenant, Default aus),
2. Kartenformat + Throttling (max. n/Std.), 3. Später: WhatsApp nur falls Pilot es hart fordert (separater
AVV + DSFA-Kapitel — ausdrücklich zweite Stufe).
**Nachweis:** synthetische Dringend-Mail → Teams-Karte < 60 s, Body-Leak-Test (Karte enthält keinen Mail-Text).
**Aufwand:** S. **Abhängig von L1.** **Revier:** engine-extractor + azure-platform.

### L7 — ERP-/Branchensoftware-Brücke
**Ziel:** „Mail → Vorgang im Betriebssystem des Handwerkers" — Petras 22 Integrationen kontern wir nicht 1:1,
sondern mit **einer sauberen Brücke + gezielten Pilot-Integrationen**.
**Ansatz (3 Stufen):**
1. **Generischer Export:** Aus dem bestehenden Aufgaben-Flow (`/tasks`, 4-Augen) zusätzlich „**An System
   senden**": signierter **Outbound-Webhook** (JSON: Kontakt, Anliegen, Dringlichkeit, Mail-`webLink`) —
   damit koppelbar an Zapier/Make/eigene ERP-Middleware.
2. **Pilot-Integration:** Die Software DES Pilotkunden direkt anbinden (1 Ziel-ERP, z. B. TAIFUN o. ä. —
   nach Pilot-Auswahl), Auth im Key Vault.
3. **Katalog:** weitere Konnektoren nachfrage-getrieben.
**Invariante:** Anlage im Fremdsystem NUR nach 4-Augen-Bestätigung (wie To Do heute) — kein Auto-Create.
**Nachweis:** Webhook-Contract-Test + Pilot-Abnahme im Echtsystem.
**Aufwand:** Stufe 1 S · Stufe 2 M–L (abhängig vom ERP). **Welle 3.** **Revier:** engine-extractor + graph-integrator.

### L8 — Marktreife / Produktisierung (parallel ab Welle 1)
**Ziel:** Von „Pilot bei einer Firma" zu kaufbarem Produkt — Petras eigentlicher Vorsprung.
**Bausteine:**
1. **Onboarding-Runbook → Self-Service:** zentrale Bereitstellung (M365-Admin, existiert) + Skript für
   Entra-Consents (E4/E5/E11 gebündelt als eine Admin-Consent-URL) + Subscription-Provisionierung je Postfach.
2. **Mandantenfähigkeit:** heute Single-Tenant (Pilot-Tenant hardcoded als Default) → Tenant-Konfig je
   Kunde (Settings-Store aus L2 wiederverwenden), getrennte KB/Signaturen/Whitelists je Tenant.
3. **AVV-/Compliance-Paket:** AVV-Vorlage + TOMs + Unterauftragsverarbeiter-Liste (Azure/Mistral — Vorarbeit
   in `infra/Datenfluss-AVV.md`), DSFA-Vorlage für Kunden. **Unser USP gegen Petras „EU-ready"-Marketing:
   wir legen die Nachweise bei.**
4. **Pricing-Hypothese** (an Petra kalibriert): z. B. Einzelplatz ~29–49 €/Postfach/Monat (wir haben keine
   Telefonie-Kosten) ODER Betriebspaket ~149 €/Monat bis 10 Postfächer — mit Pilot validieren.
5. Website/Branchenseite + 2-Minuten-Demo-Video (Petras YouTube-Playbook).
**Aufwand:** fortlaufend; 2–4 sind Geschäfts-, nicht Codethemen. **Revier:** Supervisor + azure-platform + extern.

---

## C) Reihenfolge-Empfehlung & Meilensteine

1. **M0 (sofort):** Welle-0-Gates abräumen (T1-Scoring = 1 h Mensch; E2-DSFA anstoßen; E4/E11-Consents).
2. **M1 „Entwurf liegt bereit":** L2-Settings-Sync + Worker-Drafts auf Test-Postfach — *das eine Feature,
   das im Verkaufsgespräch gegen Petra zieht.* (L1 fällt dabei mit ab.)
3. **M2 „Outlook zeigt's":** L4-Panel + L6-Teams-Karte → demo-fähiges Gesamtbild.
4. **M3 „Es lernt":** L5 Stufe 1–2 (KB-Blob + Pflege-UI), danach Stufe 3.
5. **M4 (Entscheidung):** L3 Auto-Antwort opt-in — nur mit BR/DSFA; L7 Stufe 1–2 nach Pilot-ERP-Wahl.
6. **Durchgehend:** L8-Produktisierung ab M1.

**Nicht verhandelbar in allen Wellen:** EU-Datenresidenz, Datenminimierung (nie Bodies in Logs/Notifications),
KI-Kennzeichnung, 4-Augen als Default, jede Scheibe mit funktionalem Nachweis, Guard-Verdikt vor jedem
Invarianten-berührenden Schritt (L2-Hintergrund-Drafts, L3, L5-Stufe-3).
