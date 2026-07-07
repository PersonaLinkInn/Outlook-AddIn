---
name: windows-ps-deploy
description: Windows-Deploy-Gotchas dieses Projekts — PowerShell-5.1-Encoding (UTF-8-ohne-BOM bricht), func-publish-Sprach-Erkennung, Staging-Deploy-Sequenz, Smoke /api/health. Laden bei .ps1-/Deploy-Arbeit.
---

# Windows-Deploy-Gotchas — Projekt-Referenz

Konkret beim ersten EU-Deploy (2026-06-30) aufgetreten. Diese Punkte vor jedem Deploy/Pilot beachten.

## PowerShell-5.1-Encoding (bricht .ps1 mit Sonderzeichen)
- Windows PowerShell 5.1 liest `.ps1`-Dateien als **cp1252**, NICHT UTF-8. Ein UTF-8-**ohne-BOM**-Skript mit
  Umlauten/Gedankenstrich (`—`) wird fehl-decodiert (`â€"`) → **ParserError**, das Skript läuft gar nicht.
- **Fix:** `.ps1` als **UTF-8-mit-BOM** oder **ASCII-only** speichern. Beim programmatischen Schreiben einer
  Datei OHNE BOM: `[System.IO.File]::WriteAllText(path, text)` (UTF-8 ohne BOM) — für `.ps1` NICHT geeignet
  bei Sonderzeichen; dann ASCII (`Out-File -Encoding ascii`) ODER BOM erzwingen.
- **Nachweis (objektiv):** `[System.Management.Automation.Language.Parser]::ParseFile($path,[ref]$null,[ref]$errs)`
  → `$errs` leer.
- Betroffen waren: `infra/scripts/register-backend-entra-app.ps1`, `set-keyvault-secret.ps1`, `backend/build_deploy.ps1`.

## cmd vs. PowerShell
- Die Deploy-Anleitung + Skripte sind **PowerShell** (`$RG`, `.ps1`). In cmd.exe ist `$RG` Literaltext → Fehler.
  Immer in PowerShell ausführen (Prompt `PS C:\…>`).

## func publish — Sprach-Erkennung
- `func azure functionapp publish` erkennt die Sprache an **`local.settings.json`** (`FUNCTIONS_WORKER_RUNTIME`).
  Fehlt sie im Publish-Verzeichnis → „Worker runtime cannot be 'None'". **Fix:** `local.settings.json`
  (`{"IsEncrypted":false,"Values":{"FUNCTIONS_WORKER_RUNTIME":"python","AzureWebJobsStorage":""}}`, KEINE Secrets)
  ins Staging legen, ODER `--python` an den publish-Befehl. `.funcignore` hält local.settings.json vom Upload fern.

## Staging-Deploy-Layout (Flat-Deploy-Importbruch vermeiden)
- Aus `backend/` zu publishen flacht die Module ins wwwroot-Root → paket-relative Importe (`from .config`)
  brechen. **Stattdessen** Staging `backend/.deploy/` mit `function_app.py`+`host.json`+`requirements.txt` im
  Root und `backend/`+`engine/` als **echte Paket-Unterordner**; publish AUS `.deploy/`.
- Catch-all-Route in `function_app.py` als `route="{*route}"` (OHNE führenden Slash) → Template `api/{*route}`.
  Mit führendem Slash entsteht `api//{*route}` → „route template separator '/' cannot appear consecutively" → Host startet nicht.

## Deploy-Sequenz (dev, Referenz — Details: infra/Deploy-Runbook.md)
```powershell
cd backend; .\build_deploy.ps1            # Staging bauen (engine vendoren, local.settings, function_app)
cd .deploy; func azure functionapp publish "<funcapp>"   # aus dem Staging
# Smoke: GET https://<host>/api/health  ->  {"status":"ok","region":"<EU-Region>"}
```
Plattform-CORS für den Add-in-Origin: `az functionapp cors add --name <funcapp> -g <rg> --allowed-origins https://localhost:3000`.

## Secrets/DSGVO
- `local.settings.json` enthält NIE echte Keys (nur Runtime-Flags); LLM-Key kommt aus Key Vault via Managed Identity.
- `.ps1`-Skripte: Key-Eingabe verborgen (`Read-Host -AsSecureString`), nie als Parameter/History.
