# infra/ — EU-Hosting & Plattform (WS-3)

**Revier:** `azure-platform` · **lädt Skills:** azure-hosting-eu, dsgvo-compliance, session-coordination

EU-konforme Hosting-, Secrets- und Deploy-Basis fuer das `backend/`-Service. **DoD = real deploybar**
(validierbares Bicep + vollstaendiges Runbook). In dieser Umgebung wurde **nichts real deployt**
(kein Azure-Login/keine Subscription); der echte Deploy ist dokumentierte **User-Aktion**.

## Entscheidung (Region & Compute)
- **Region:** Germany West Central (EU, DE-Jurisdiktion) — konsistent zur Mistral-DataZone aus Spike B.
  Alternative: Sweden Central. Umstellbar in `bicep/env/*.bicepparam`.
- **Compute:** Azure Functions **Flex Consumption** (Python 3.11) — scale-to-zero, **keyless** Storage
  via Managed Identity (kein Storage-Key, keine Content-Share).
- **Secrets:** Azure **Key Vault** (RBAC) + **System-Managed-Identity**; LLM-Key zur Laufzeit per
  `DefaultAzureCredential` gezogen — **kein Klartext-Secret** in Repo/App-Settings.
- **Umgebungen:** getrennt `dev` + `pilot`.

## Struktur
```
infra/
  bicep/
    main.bicep                 # RG-scoped Orchestrator
    modules/
      monitoring.bicep         # Log Analytics + App Insights (kein Mail-Inhalt)
      keyvault.bicep           # Key Vault (RBAC, Soft-Delete, Purge-Protection)
      storage.bicep            # Storage (keyless, allowSharedKeyAccess=false)
      functionapp.bicep        # Function App Flex Consumption (Python) + Managed Identity
      roles.bicep              # Key Vault Secrets User + Storage Blob Data Owner
    env/
      dev.bicepparam
      pilot.bicepparam
  scripts/
    register-backend-entra-app.ps1   # Backend-API-Registrierung (Audience/Scope)
    set-keyvault-secret.ps1          # LLM-Key setzen/rotieren (Eingabe verborgen)
  Deploy-Runbook.md            # reproduzierbare az/bicep-Schritte (User-Aktion)
  Datenfluss-AVV.md            # Region/Subverarbeiter/AVV-Kette, Logging-Disziplin
  Backend-Entra-App.md         # Audience/Issuer-Vertrag (mit WS-4 abzustimmen)
```

## Start
1. `Deploy-Runbook.md` lesen → `az`-Voraussetzungen (CLI ist hier **nicht** installiert: `winget install Microsoft.AzureCLI`).
2. Pre-Flight Flex-Region → `az bicep build` + `what-if` (Validierungs-Nachweis) → Deploy.
3. Backend-Entra-App registrieren → `backendAudience` setzen → LLM-Key ins Key Vault.

## Offen / Abstimmung
- **WS-4 (graph-integrator):** Audience/Scope/Issuer bestaetigen (`Backend-Entra-App.md`).
- **Compliance-Blocker (Phase 0):** Interim-Engine = US-Anthropic → EU-Engine vor Pilot scharf schalten
  (`Datenfluss-AVV.md`). Hosting laesst Provider-Wechsel ohne Umbau zu.

## DoD
Service real deploybar; antwortet aus EU-Region; Secret aus Key Vault (nicht App-Setting-Klartext);
Datenfluss dokumentiert. Vor „fertig": Freigabe durch `security-compliance-guard` (4-Augen).
