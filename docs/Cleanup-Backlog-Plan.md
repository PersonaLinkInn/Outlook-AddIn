# 🧹 Cleanup- & Deploy-Härtungs-Plan (nach erstem EU-Deploy)

**Rolle:** Project-Coordinator · **Stand:** 2026-06-30 · **Status:** geplant, Dispatch in Wellen
**Kickoff:** `docs/Cleanup-Backlog-Kickoff.md`. **Voraussetzung:** EU-Deploy (dev) live, End-to-End ok
(`docs/SESSION-HANDOFF.md` → „🚀 EU-Deploy (dev) LIVE").
**Ziel/Gate:** Pilot-Deploy läuft reibungslos — `.ps1` parsen in PS 5.1 fehlerfrei, `func publish` ohne
`--python`, `/health` zeigt echte Region, Add-in-Config sauber getrennt (Dev-Test bricht nicht),
pytest 134/2 + Proofs grün, Guard-Freigabe.

> **Außerhalb dieser Sitzung (sichtbar geparkt):** EU-residente Engine (US-Anthropic-Blocker — der eigentliche
> Pilot-Blocker), zentrale M365-Bereitstellung, DSFA/Pen-Test, BetrVG §87.

---

## 1. Skill-Gap
**Vorhanden & ausreichend für die meisten Items:** azure-hosting-eu, backend-api-design, officejs-addin,
addin-backend-auth, dsgvo-compliance, vier-augen-review, session-coordination.
**Neu angelegt (2026-06-30):**
- `windows-ps-deploy` — die wiederkehrenden Windows-Deploy-Gotchas: PS 5.1 liest UTF-8-ohne-BOM als cp1252
  (Skripte ASCII/UTF-8-BOM halten); `func publish` braucht `local.settings.json` (FUNCTIONS_WORKER_RUNTIME)
  oder `--python`; Staging-Deploy-Sequenz (`build_deploy.ps1` → publish aus `.deploy/`); Smoke `/api/health`.

## 2. Workstreams (revier-disjunkt)

### WC-1 · infra-`.ps1`-Encoding + Region-App-Setting — **azure-platform** (Revier: `infra/`)
- `infra/scripts/register-backend-entra-app.ps1` + `set-keyvault-secret.ps1`: **re-encode** (UTF-8-mit-BOM
  ODER ASCII-only), sodass sie in Windows PowerShell 5.1 **parsefehlerfrei** laufen. (Beide brachen vorher an
  `—`/Umlauten.) Logik unverändert.
- **Region-App-Setting:** im Bicep (`infra/bicep/modules/functionapp.bicep` o. `main.bicep`) das App-Setting
  **`REGION`** = Deploy-Region (z. B. `germanywestcentral`, aus dem `location`-Param ableiten) setzen.
  Env-Var-Name **`REGION`** mit WC-2 (config.py) abgestimmt.
- **Skills:** azure-hosting-eu, windows-ps-deploy, dsgvo-compliance. **Nachweis:** `Parser::ParseFile` ohne
  Fehler für beide Skripte (Ausgabe mitliefern); Bicep `az bicep build` ok (kein Live-Deploy nötig).

### WC-2 · Staging-Build + Region-Read — **engine-extractor** (Revier: `backend/`)
- `backend/build_deploy.ps1`: **re-encode** (parsefehlerfrei PS 5.1) **und** `local.settings.json`
  (`{"IsEncrypted":false,"Values":{"FUNCTIONS_WORKER_RUNTIME":"python","AzureWebJobsStorage":""}}`, **KEINE
  Secrets**) ins Staging-Root legen → `func publish` erkennt Python ohne `--python`. `.funcignore` lässt
  `local.settings.json` weiterhin vom Upload aus.
- `backend/config.py`: Region aus Env-Var **`REGION`** lesen (Default `local-dev`), sodass `/health` die reale
  Region zeigt. Name mit WC-1 abgestimmt.
- `backend/README.md`: Deploy-Befehlsfolge nachziehen (kein `--python` mehr nötig).
- **Skills:** backend-api-design, azure-hosting-eu, windows-ps-deploy. **Nachweis:** `Parser::ParseFile` ok;
  `/health` liefert mit gesetztem `REGION` die echte Region (Unit/Proof); pytest **134/2** + alle `backend/tests/proof_*.py` grün.

### WC-3 · Add-in-Config env/global-getrieben — **addin-developer + graph-integrator** (Revier: `addin/`, datei-disjunkt)
- **addin-developer** (`backendConfig.ts`, `taskpane.html`): Hardcode-Default (`…azurewebsites.net/api`)
  entfernen → Default zurück auf `https://localhost:8000`; **dokumentierte Dev-Override** bereitstellen
  (z. B. Global `globalThis.__EMAILASSISTANT_BACKEND_URL__` injiziert in `taskpane.html` ODER eine committed
  `dev.config`), sodass das LAUFENDE Dev-Add-in weiter auf `https://emailassist-dev-func-etadaf.azurewebsites.net/api`
  zeigt und der Outlook-Test NICHT bricht. Prod/Pilot via Build-Env (`BACKEND_URL`).
- **graph-integrator** (`authConfig.ts`): analog für `BACKEND_APP_ID` — Hardcode-Default (`7a7936e4-…`)
  entfernen → zurück auf Platzhalter; Dev-Override via Global `__EMAILASSISTANT_BACKEND_APP_ID__` (gleiche
  taskpane.html-Injektion). `isBackendAppConfigured()` muss mit dem Override true werden.
- **Abstimmung:** beide nutzen DIESELBE Global-Injektion in `taskpane.html` (addin-developer-Revier) — Werte
  (`BACKEND_URL`, `BACKEND_APP_ID`) dort an EINER Stelle, klar als Dev-Test-Override kommentiert.
- **Skills:** officejs-addin, addin-backend-auth, dsgvo-compliance, session-coordination. **Nachweis:**
  `npx tsc --noEmit` + `npm run build` + `npm run proof` grün; dokumentierter Weg, dass das Dev-Add-in
  weiter auf das deployte Backend zeigt (Outlook-Test bleibt funktionsfähig).

### WC-4 · Guard-Review — **security-compliance-guard** (read-only)
- `backend/function_app.py`-Hülle (ANONYMOUS-Begründung, `_StripRoutePrefix`, Catch-all-Route `api/{*route}`),
  die `.ps1`-Encoding-Fixes, das `local.settings.json` (keine Secrets), die Region-Verdrahtung, die
  Add-in-Config-Trennung (kein Prod-Hardcode mehr; Dev-Override nur als solcher gekennzeichnet).
  Secrets-Hygiene gesamt. **Skills:** vier-augen-review, dsgvo-compliance. **Gate vor „fertig".**

## 3. Reihenfolge
1. **Wave 1 (parallel):** WC-1 (infra), WC-2 (backend), WC-3 (addin) — disjunkte Reviere. Abstimmpunkt: Env-Var
   **`REGION`** zwischen WC-1 (Bicep setzt) und WC-2 (config liest) — Name fix vorgegeben, kein Konflikt.
2. **Wave 2:** WC-4 Guard-Review (Abschluss).

## 4. Risiken
| Risiko | Gegenmaßnahme |
|---|---|
| `.ps1`-Fix führt neue non-ASCII-Zeichen ein | Nachweis = `Parser::ParseFile` ohne Fehler (objektiv) |
| Add-in-Config-Fix bricht laufenden Outlook-Test | Dev-Override (Global in taskpane.html) Pflicht-Teil von WC-3 |
| Region-Env-Var-Name-Mismatch (Bicep↔config) | Name `REGION` fix vorgegeben; Guard prüft |
| Scope-Creep Richtung EU-Engine/Pilot | bewusst außerhalb dieser Sitzung gehalten |
