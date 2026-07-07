# 📊 Projekt-Statusbericht — Outlook-Add-In EmailAssistant

**Stand:** 2026-06-30 · **Rolle:** Project-Coordinator · **Zusammenfassung der Aufbau-Session**
*Scanbarer Gesamtstand. Detail-Verläufe: `docs/SESSION-HANDOFF.md`. Pläne: `docs/*-Plan.md`.*

> ⚠️ **Teilweise überholt (Vermerk Gesamtreview 2026-07-07):** Aktueller Stand = Konsolidierung oben in
> `SESSION-HANDOFF.md` + kanonische Restliste `docs/Pilot-Restliste.md`. Seit diesem Bericht: EU-Mistral
> ist die AKTIVE Engine des Dev-Backends (nicht mehr US-Anthropic), zentrale Bereitstellung ist erfolgt
> (Unified-Manifest-ZIP), UI auf Ein-Klick-Freigabe umgestellt.

## 1. Was das Projekt ist
Outlook-**Add-in**: KI-Antwortentwürfe **nach 4-Augen-Prinzip** + **CRM-light** (Aufgaben → Microsoft
To Do/Planner via Graph), **EU-gehostet**, **pilot-first**. KI-Inhalte als KI gekennzeichnet (EU AI Act),
kein Auto-Versand/Auto-Anlegen.

## 2. Roadmap-Stand — alle Kernphasen abgeschlossen
| Phase | Inhalt | Status |
|---|---|---|
| **0** Validierung | Spike A (SSO/Graph) grün; Spike B → Anthropic als Interim-Engine | ✅ |
| **1** Engine & EU-Backend | `engine/` + FastAPI-Backend `/draft /summary /categorize /tasks /health`, Token-Validierung, EU-IaC, Key Vault | ✅ finalisiert |
| **2** Add-in MVP (4-Augen) | Task-Pane: Mail → Entwurf → Freigabe → einfügen; **No-Auto-Send technisch erzwungen** | ✅ finalisiert |
| **3** KI-CRM light (4-Augen) | Aufgaben aus Mail → Bestätigung → To-Do-Anlage via Graph; **No-Auto-Create**, manuelle Zuweisung | ✅ finalisiert |
| **Cleanup** | Deploy-Hygiene (.ps1-Encoding, func-publish, Region, Config-Trennung) | ✅ finalisiert |
| **EU-Deploy (dev)** | Backend real in GWC deployt, End-to-End live | ✅ live |
| **Add-in-Hosting** | Frontend dauerhaft auf Storage Static Website (GWC) | ✅ deployt |

Jede Phase mit **funktionalem Nachweis** + Compliance-Gate (security-compliance-guard, „Freigabe mit Auflagen").
Tests: **pytest 134 passed/2 skipped**, Add-in-Headless-Proofs grün (proof_addin/crmtasks/taskgraph/manifest),
backend-Proofs grün, bicep build exit 0.

## 3. Was LIVE ist (dev-Umgebung)
**Resource Group `rg-emailassist-dev`, Region Germany West Central (EU).**
| Komponente | Wert |
|---|---|
| **Backend (Azure Function)** | `emailassist-dev-func-etadaf` · `https://emailassist-dev-func-etadaf.azurewebsites.net/api/health` → 200 |
| **Key Vault** | `emailassistdevkvetadafrr` · Secret `llm-api-key` (via Managed Identity, kein Klartext) |
| **Backend-Entra-App** | `BACKEND_APP_ID = 7a7936e4-a82c-4798-9cf4-47c81b0cc3dd` · Scope `access_as_user` · v2-Token |
| **Add-in-Host (Static Website)** | `emailassistdevwebetadaf` · `https://emailassistdevwebetadaf.z1.web.core.windows.net` |
| **Add-in-Entra-App (Client)** | `79230494-f888-4252-8576-baf6e7445ce6` |
| **Pilot-Tenant** | `d04b30c6-8122-4f1b-b1a7-588420b2be02` |
| **Add-in-GUID** | `ff38b235-7328-4ed1-b327-373c6b42a48b` (XML+JSON identisch; geaendert 2026-07-03 fuer die zentrale Bereitstellung) |

**End-to-End bewiesen:** Add-in → Token B → EU-Backend → Key Vault → Engine → gegroundeter Entwurf.
Frontend lädt vom EU-Host (Browser-Check grün). Manifest valide + zentral hochgeladen.

## 4. Architektur (Ist)
```
addin/    Task-Pane (TS/Office.js): 4-Augen-UI, Token B, host-konfigurierbar (ADDIN_HOST). Gehostet auf Static Website (GWC).
backend/  FastAPI als Azure Function (Flex Consumption, Python, GWC): /draft /summary /categorize /tasks /health
          + Entra-Token-Validierung + CORS + KI-Kennzeichnung. LLM-Key aus Key Vault (Managed Identity).
engine/   KI-Kern (Python): analyze_and_draft (reply/improve), summarize_thread, categorize_mail, extract_tasks; RAG (BM25).
graph/    Token-Contract (zwei Audiences: Graph-Token A im Add-in, Backend-Token B; kein OBO Phase 1).
infra/    Bicep: Function App + Key Vault + App Insights + Managed Identity + Static-Website-Konto; Deploy-Runbook.
tests/    pytest (Engine/Backend/Auth/Contract) + Add-in-Headless-Proofs.
```

## 5. ⚠️ Stehende Blocker VOR Pilot (mit echten Kundenmails)
1. **EU-residente Engine — der eigentliche Blocker.** Backend ist EU-gehostet, ABER der LLM-Call geht weiter an
   **`api.anthropic.com` (US)**. Bis Mistral-DataZone (aus Spike B deployt) / Anthropic-EU / Bedrock-EU scharf ist:
   **nur synthetische/anonymisierte Mails**. → eigene Sitzung.
2. **Zentrale M365-Bereitstellung:** Propagierung läuft (Stunden); für Classic/Mac M365-Admin der Pilotfirma nötig.
3. **Recht/Compliance:** DSFA abschließen, Pen-Test (externe Stelle), **BetrVG §87** vor KI-Personen-Zuweisung.
4. **Pre-Prod-Härtung (minors):** Dev-Override im Prod-Build strippen (taskpane.html), `set-keyvault-secret.ps1`
   `--file` statt `--value`, Audit-Log hash-only persistieren, Region-Label-Read (erledigt), KV public-network härten.

## 6. Skills & Team (aufgebaut)
**Skills:** dsgvo-compliance, vier-augen-review, officejs-addin, graph-api-reference, session-coordination
(Bestand) + **backend-api-design, azure-hosting-eu, addin-backend-auth, addin-4augen-ui, crm-task-4augen,
windows-ps-deploy, addin-hosting** (diese Session).
**Agenten:** project-coordinator (Lead) · engine-extractor · addin-developer · graph-integrator · azure-platform ·
qa-verifier · security-compliance-guard. Arbeitsweise: `/goal`-Sitzungen → revier-disjunkte Wellen, funktionaler
Nachweis statt „build OK", 4-Augen-Gate vor „fertig".

## 7. Nächste sinnvolle Schritte
1. **EU-Engine scharf schalten** (löst den Kern-Blocker → Pilot mit echten Daten denkbar). Mistral-DataZone ist deployt.
2. **Phase 4 — Härtung & Auswertung:** Observability, Audit-Log-Persistenz, A/B-Re-Run (EU vs. Baseline, gehärteter Prompt), Pen-Test/DSFA-Vorbereitung, Pilot-KPIs.
3. **Pre-Prod-Härtung** der minors (eigene kleine Scheibe).
*(Pläne jeweils als `/goal`-Prompt im etablierten Stil — siehe `docs/*-Kickoff.md`.)*

## 8. Doku-Karte
- **Stand/Verlauf:** `docs/SESSION-HANDOFF.md` (detaillierte Phasen-Historie).
- **Pläne:** `docs/Phase-1-Plan.md`, `Phase-2-Plan.md`, `Phase-3-Plan.md`, `Cleanup-Backlog-Plan.md`, `Addin-Hosting-Plan.md`.
- **Kickoffs (Goal-Prompts):** `docs/*-Kickoff.md`.
- **Verträge/Setup:** `graph/Token-Contract.md`, `docs/Spike-B-Engine-EU.md`, `docs/Entra-App-Setup.md`, `infra/Deploy-Runbook.md`, `infra/Datenfluss-AVV.md`.
