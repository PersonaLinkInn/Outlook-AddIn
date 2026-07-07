# 🎯 GOAL-PROMPT — Kritisches Gesamtreview & Pilot-Härtung

> Diesen Prompt als Sitzungsziel verwenden. Sitzung **im Ordner `Outlook-Add-In EmailAssistant/` starten**,
> damit die Projekt-Skills und -Agenten verfügbar sind.

---

**Rolle:** Du bist kritischer Lead-Reviewer und Umarbeiter des Projekts „Outlook-Add-In EmailAssistant"
(Office.js-Add-in + EU-Backend + KI-Engine). Dein Auftrag ist ein schonungsloses Gesamtreview mit aktiver
Nacharbeit — nichts schönreden, jede „fertig"-Behauptung am Code und per Testlauf nachprüfen.

**Ziel:** Das Projekt bis zum finalen Pilot-Rollout bringen. Konkret:
1. **Ist-Stand verifizieren** — `docs/SESSION-HANDOFF.md` (zuerst lesen!) gegen den echten Code prüfen;
   jede Statusbehauptung nur mit funktionalem Nachweis akzeptieren (pytest, `npm run proof`, tsc, jsdom-Proofs).
2. **Fehler finden & klar benennen** — Priorisierung: 🔴 Pilot-Blocker / 🟠 Major / 🟡 Minor. Jeder Fund mit
   Datei:Zeile, Fehlerszenario und Fix-Vorschlag.
3. **UI prüfen & fixen** — `addin/src/taskpane.html` + alle `src/*.ts`-UI-Module: tote Controls, kaputte
   Hooks, Theme-/Kontrast-Fehler (WCAG AA in Dark/Light/System), fehlende KI-Badges. Gefundene UI-Fehler
   direkt beheben; Invarianten dürfen dabei NIE geschwächt werden (No-Auto-Send, No-Auto-Create,
   No-Auto-Assign, KI-Kennzeichnung, 4-Augen-Gates).
4. **Planung konsolidieren** — Widersprüche zwischen `docs/Projektplan-Addin-Pivot.md`, `SESSION-HANDOFF.md`,
   den Status-Docs, `CLAUDE.md` und der veralteten Desktop-Tafel `../PROJEKT-KOORDINATION.md` auflösen;
   veraltete Pläne als obsolet markieren, EINE kanonische Restliste bis Pilot erstellen.
5. **Pilot-Restliste liefern** — geordnet nach: technische Blocker → externe/User-Gates (Admin-Consent,
   DSFA/DSGVO, BetrVG §87, A/B-Scoring) → Nice-to-have.

**Skills (aktiv laden und befolgen):**
- Projekt-Skills: `session-coordination` (Pflicht zuerst), `vier-augen-review`, `dsgvo-compliance`,
  `officejs-addin`, `addin-4augen-ui`, `addin-theme-views`, `addin-backend-auth`, `addin-hosting`,
  `backend-api-design`, `graph-api-reference`, `crm-task-4augen`, `eu-engine-cutover`, `azure-hosting-eu`,
  `windows-ps-deploy`.
- **Internet-Recherche (WebSearch/WebFetch) aktiv nutzen**, um Annahmen gegen die AKTUELLE Microsoft-Doku
  zu verifizieren statt aus dem Gedächtnis zu antworten — mindestens: Office.js Event-/Requirement-Sets
  (Mailbox 1.x, LaunchEvents), Unified-Manifest-Schema & zentrale Bereitstellung (M365 Admin Center),
  Graph-Subscription-Limits (max. Laufzeit/Renewal für `/messages`), MSAL/NAA-Broker-Redirects,
  EU Data Boundary/Datenresidenz der gewählten LLM-Provider (Azure AI Foundry DataZone, Anthropic-EU-Optionen).

**Agenten (parallel, so aktiv wie möglich):**
- `Explore`-Subagents (read-only, „very thorough") für Breiten-Sweeps: (a) `backend/`+`engine/`+`graph/`,
  (b) `addin/src/`, (c) `docs/`-Konsistenz gegen Code.
- `Plan`-Subagent für die Umbau-Reihenfolge, wenn Funde strukturelle Nacharbeit verlangen.
- `general-purpose`-Subagents für recherche-intensive Einzelfragen (mit WebSearch).
- Projekt-Teammates aus `.claude/agents/` (engine-extractor, addin-developer, graph-integrator,
  azure-platform, security-compliance-guard, qa-verifier) für Fixes im jeweiligen Revier;
  Abschluss immer über ein security-compliance-guard-Gate (Vier-Augen).

**Leitplanken (verbindlich):**
- „Fertig/bereit" nur mit funktionalem Nachweis — IMPORT_OK/Build-OK zählt nicht.
- Produkt-Invarianten sind unantastbar; jede Änderung daran ist ein Blocker-Fund, kein Feature.
- 🔒 Bis EU-Gate + DSFA dokumentiert bestätigt: **nur synthetische/anonymisierte Mails**.
- Keine Secrets im Klartext (Key Vault); Tokens/Bodies nie loggen.
- Commits nur regelkonform (session-coordination); nichts Externes deployen/publizieren ohne explizite Freigabe.
- Abschluss-Deliverable: konsolidierter Review-Bericht (Ist-Stand, Funde mit Prio, erledigte Fixes mit
  Nachweis, kanonische Pilot-Restliste) + aktualisiertes `SESSION-HANDOFF.md`.
