# Outlook-Add-In EmailAssistant

KI-gestützter Outlook-Client als **Office.js-Add-in** (Pivot weg vom eigenständigen Desktop-Client).
Eigenständiges Projekt; entstanden aus `EmailAssistant Schmidt - Kopie`.

## Zielbild
- **E-Mail:** KI erstellt Antwortentwürfe, Versand **nur nach 4-Augen-Freigabe**.
- **CRM (light):** KI erkennt Aufgaben aus Mails → Microsoft To Do/Planner-Tasks via Graph.
- **Add-in** statt eigenem Client → „voll synchron" + „wie Outlook" geschenkt (läuft *in* Outlook).
- **KI EU-gehostet** (Azure OpenAI EU / Claude über EU-Pfad).
- **Erst Pilot, dann Multi-Tenant-Produkt.**

## Architektur (Nordstern)
```
engine/    KI-Kern: retrieve() + llm_complete() + analyze_and_draft()   (Python)
backend/   EU-Service: POST /draft, /summary, /tasks; Key Vault          (Azure Function/Container)
graph/     Entra-SSO + Microsoft Graph (To Do/Planner, Mail-Kontext)
addin/     Office.js Task-Pane: manifest.xml, 4-Augen-UI                 (TypeScript)
infra/     EU-Hosting, IaC, Deploy
tests/     Smoke- & Qualitätstests
docs/      Plan & Referenzen
```

## Arbeitsregeln (verbindlich für alle Sitzungen/Teammates)
1. Lade das Skill **session-coordination** und halte dich daran (Reviere, committer-only, Hot-File-Lock).
2. „fertig/bereit" verlangt **funktionalen Nachweis**, nicht nur erfolgreichen Import/Build.
3. Jede Scheibe klein & abgeschlossen; Projekt bleibt **immer lauffähig**.
4. Nur im eigenen Revier ändern; Fremdbedarf melden, nicht selbst anfassen.
5. KI-generierte Inhalte **als KI gekennzeichnet** (EU AI Act). Secrets **nie** im Klartext — Key Vault.

## Rollen
Lead = `project-coordinator`. Teammates: `engine-extractor`, `addin-developer`,
`graph-integrator`, `azure-platform`, `security-compliance-guard`, `qa-verifier`
(siehe `.claude/agents/`). Team-Start: `docs/TEAM-PROMPT.md`.

## Referenzen
- **▶ START HIER bei neuer Session:** `docs/SESSION-HANDOFF.md` (aktueller Stand + nächste Schritte).
- **Phasenplan & Begründung:** `docs/Projektplan-Addin-Pivot.md` (kanonisch).
- **Team starten:** `docs/TEAM-PROMPT.md` · **Settings-Vorlage:** `docs/settings.example.json`.
- Agent Teams sind in `.claude/settings.json` aktiviert (`CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`).
- **Add-in-Kompatibilität (verbindlich):** `docs/Add-in-Kompatibilitaet.md`.

## Add-in-Kompatibilität (entschieden)
- **Ziel-Clients:** Outlook Web, New Outlook Windows, Classic Outlook Windows, Outlook Mac.
  **Mobile vorerst aus dem Scope** (später neu bewerten).
- **Konto:** Microsoft 365 / Exchange Online (Pflicht; IMAP/Gmail = kein Add-in).
- **Manifest:** Unified JSON (Microsoft 365). Classic/Mac werden über das beim Deploy generierte
  XML-Fallback erreicht → **zentrale Bereitstellung (M365-Admin-Center) ab früh Pflicht**.
- **Auth:** SSO/NAA + **MSAL-Dialog-Fallback** (Pflicht).
- **Coding:** defensiv gegen Requirement Sets (`isSetSupported`), Floor = schwächster Client (Mac).
- **Toolchain:** Agents/Teams Toolkit (VS Code). `addin/` = Node/TS, `backend/` = Python/EU.
