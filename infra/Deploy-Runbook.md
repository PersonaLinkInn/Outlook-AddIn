# Deploy-Runbook — EU-Hosting EmailAssistant-Backend (WS-3)

**Revier:** `azure-platform` · **Stand:** 2026-06-30 · **DoD:** real deploybar (validierbares Bicep + vollstaendiges Runbook).

Reproduzierbare Bereitstellung von Function App (Flex Consumption, Python) + Key Vault + App Insights
+ Managed Identity in **EU-Region**. Secrets ausschliesslich im Key Vault; Backend zieht sie per
Managed Identity. **Kein Klartext-Secret in Repo/App-Settings.**

> **Diese Umgebung hat KEINEN Azure-Login und KEINE Subscription.** Alle Schritte unten sind als
> **User-Aktion** auszufuehren (echtes `az login` + Subscription). Hier wurde nichts real deployt
> und es wurden keine Subscription-IDs/Secrets erfunden.

---

## Region & Compute (Entscheidung + Begruendung)

| Punkt | Wahl | Begruendung |
|---|---|---|
| **Region** | **Germany West Central** (Default; Sweden Central als Alternative) | Konsistent zur bestehenden **Mistral-DataZone** (Spike B, GWC). DE-Jurisdiktion = starkes Verkaufsargument fuer Mittelstand. Beide EU-Data-Zone. |
| **Compute** | **Azure Functions, Flex Consumption (FC1), Python 3.11** | Skill `azure-hosting-eu`: „Start: Functions, schnell/guenstig/scale-to-zero". Flex Consumption erlaubt **keyless** Storage (Managed Identity, kein Storage-Key, keine Content-Share) → staerkere Secrets-Story als klassisches Consumption. |
| **Secrets** | **Key Vault (RBAC) + System-Managed-Identity** | Behebt Alt-Schuld „Klartext-config.json". Rolle „Key Vault Secrets User", Rotation ohne Redeploy. |
| **Umgebungen** | **dev** + **pilot** (getrennte Vaults/Storage/Identity) | `env/dev.bicepparam`, `env/pilot.bicepparam`. |

---

## Voraussetzungen (User-Aktion)

1. **Azure CLI installieren** — *auf diesem Rechner aktuell NICHT installiert:*
   ```powershell
   winget install Microsoft.AzureCLI
   # Neues Terminal oeffnen, danach:
   az version
   az bicep install        # bzw. az bicep upgrade
   ```
2. **Anmelden + Subscription waehlen:**
   ```powershell
   az login
   az account set --subscription "<DEINE-SUBSCRIPTION-ID>"
   ```
3. **Resource Provider registrieren** (einmalig pro Subscription):
   ```powershell
   az provider register --namespace Microsoft.Web
   az provider register --namespace Microsoft.KeyVault
   az provider register --namespace Microsoft.Insights
   az provider register --namespace Microsoft.OperationalInsights
   az provider register --namespace Microsoft.Storage
   ```

---

## Schritt 0 — Pre-Flight: Flex-Consumption-Region pruefen

Flex Consumption ist nicht in jeder Region verfuegbar. Vor dem Deploy verifizieren:
```powershell
az functionapp list-flexconsumption-locations --query "sort([].name)" -o tsv
```
- Ist **germanywestcentral** gelistet → weiter mit Default.
- Sonst → `swedencentral` versuchen (in den `.bicepparam`-Dateien `location` umstellen).
- Faellt beides aus → **Fallback Linux Consumption (Y1)**: siehe Abschnitt „Fallback" unten.

---

## Schritt 1 — Bicep validieren (kein Deploy)

```powershell
cd "infra/bicep"

# Syntax/Build:
az bicep build --file main.bicep

# Trockenlauf gegen die Subscription (zeigt geplante Aenderungen, aendert nichts):
$RG = "rg-emailassist-dev"
az group create --name $RG --location germanywestcentral   # idempotent
az deployment group what-if --resource-group $RG --template-file main.bicep --parameters env/dev.bicepparam
```
> `what-if` ist der **Validierungs-Nachweis** vor echtem Deploy (Teil des DoD „validierbares Bicep").

---

## Schritt 2 — Deploy (dev)

```powershell
az deployment group create `
  --resource-group $RG `
  --template-file main.bicep `
  --parameters env/dev.bicepparam `
  --query "properties.outputs" -o jsonc
```
Outputs notieren: `functionAppName`, `functionAppHostName`, `keyVaultName`, `keyVaultUri`, `functionPrincipalId`.

> Die Rollen-Zuweisungen (Key Vault Secrets User, Storage Blob Data Owner) erfordern, dass der
> Deployer **Owner** oder **User Access Administrator** auf der Resource Group ist. Sonst schlaegt
> der `roles`-Modul-Teil fehl (RBAC-Berechtigung pruefen).

---

## Schritt 3 — Backend-Entra-App registrieren (Audience)

```powershell
cd "../scripts"
./register-backend-entra-app.ps1 -DisplayName "EmailAssistant Backend API (Pilot)"
```
Gibt **AUDIENCE** (`api://<backend-app-id>`) und **SCOPE** (`api://<backend-app-id>/access_as_user`) aus.
- `backendAudience` in `env/dev.bicepparam` / `env/pilot.bicepparam` setzen und **erneut deployen** (Schritt 2),
  damit das App-Setting `BACKEND_AUDIENCE` gefuellt ist.
- **Werte mit WS-4 (graph-integrator) abgleichen** — siehe `infra/Backend-Entra-App.md`.

---

## Schritt 4 — LLM-Key ins Key Vault (Secret setzen)

Voraussetzung: ausfuehrender Benutzer hat **Key Vault Secrets Officer** auf dem Vault.
Entweder beim Deploy via `secretsAdminObjectId` gesetzt, oder manuell:
```powershell
$me = az ad signed-in-user show --query id -o tsv
az role assignment create --assignee $me `
  --role "Key Vault Secrets Officer" `
  --scope (az keyvault show --name "<KEYVAULT-NAME>" --query id -o tsv)
```
Dann (Key-Eingabe verborgen):
```powershell
./set-keyvault-secret.ps1 -VaultName "<KEYVAULT-NAME>" -SecretName "llm-api-key" -ExpiresInDays 90
```
> Interim ist das der **Anthropic-Key**. Beim Umstieg auf die EU-Engine nur denselben Secret-Namen
> neu setzen (neue Version) — kein Redeploy. **Compliance-Hinweis:** s. `infra/Datenfluss-AVV.md`.

---

## Schritt 5 — Anwendungscode deployen (Backend, WS-2)

> Hosting-Aufgabe (WS-3) endet an der bereitgestellten Plattform. Der Backend-Code (`backend/`,
> engine-extractor) wird per Identity-based Deployment in den Flex-Consumption-Plan geladen:
```powershell
# aus dem backend/-Ordner (Func Core Tools v4):
func azure functionapp publish "<FUNCTION-APP-NAME>"
```

---

## Schritt 6 — Funktionaler Nachweis (Smoke-Test)

```powershell
$host = "<functionAppHostName>"   # aus den Deploy-Outputs

# (a) Health aus EU-Region (sobald backend/health-Endpunkt deployt ist):
curl "https://$host/api/health"

# (b) Beleg, dass der Key aus dem Key Vault gezogen wird (NICHT der Wert):
az keyvault secret show --vault-name "<KEYVAULT-NAME>" --name "llm-api-key" --query "attributes" -o jsonc

# (c) Region pruefen:
az functionapp show --name "<FUNCTION-APP-NAME>" --resource-group $RG --query "location" -o tsv
```
**DoD erfuellt, wenn:** Service antwortet aus EU-Region UND ein `/draft`-Call (WS-2) funktioniert,
ohne dass der LLM-Key je als Klartext-App-Setting oder im Repo lag.

---

## Schritt 7 — Pilot-Umgebung

Schritte 1–6 mit `env/pilot.bicepparam` und `$RG = "rg-emailassist-pilot"` wiederholen.
**Sperre:** Solange Interim-Engine = US-Anthropic, **keine echten Kundenmails** im Pilot (s. Datenfluss-Doku).

---

## Provider auf EU umschalten (WT-2 · EU-Engine-Cutover, `docs/EU-Engine-Plan.md`)

**Ziel:** Backend ruft statt `api.anthropic.com` (US) den EU-residenten Mistral-Endpoint (Azure AI
Foundry, DataZone Germany West Central). **Nur ausfuehren, wenn beide Gate-Bedingungen erfuellt sind**
(A/B „EU ≥ Baseline" UND Datenfluss-Doku — s. `infra/Datenfluss-AVV.md` Abschnitt 3). Vorher bleibt
`AI_PROVIDER=anthropic` der aktive Standard — diese Schritte sind vorbereitet, **nicht** automatisch
scharf.

Bekannte, verifizierte Werte (Stand 2026-07-01, real per `az resource show` geprueft):

| Wert | Inhalt |
|---|---|
| Foundry-Ressource | `personalink-resource`, Resource Group **`EServiceSchmidt`** (ausserhalb der Backend-RG!), Region `germanywestcentral` |
| `AZURE_AI_BASE_URL` | `https://personalink-resource.services.ai.azure.com/api/projects/personalink/openai/v1/` |
| `AZURE_AI_DEPLOYMENT` | `Mistral-Large-3` |
| Backend Function App (dev) | `emailassist-dev-func-etadaf`, Resource Group `rg-emailassist-dev` |

### a) Foundry-Rolle der Function-App-Managed-Identity setzen (User-/Azure-Aktion)

Die Foundry-Ressource liegt in einer **anderen Resource Group** als das Backend → keine deklarative
Bicep-Rollenzuweisung (Scope-Wechsel ueber RG-Grenzen), sondern expliziter CLI-Schritt:

```powershell
# Principal-ID der Function-App-Managed-Identity (Beispielwert dev, real per az ermittelt):
# emailassist-dev-func-etadaf -> 7d78b6c4-cb91-40b4-b496-a6918d47a335 (Stand 2026-07-01 -- neu ermitteln, falls App neu erstellt wurde)
$FUNC_PRINCIPAL_ID = az functionapp show --name "<FUNCTION-APP-NAME>" -g "<RG>" --query "identity.principalId" -o tsv

$FOUNDRY_ID = az resource show --name "personalink-resource" -g "EServiceSchmidt" `
  --resource-type "Microsoft.CognitiveServices/accounts" --query "id" -o tsv

az role assignment create --assignee $FUNC_PRINCIPAL_ID `
  --role "Cognitive Services User" `
  --scope $FOUNDRY_ID
```
> Rollen-Optionen: **„Cognitive Services User"** (Built-in-ID `a97b65f3-24c7-4388-baec-2e87135dc908`,
> reicht fuer Inference-Aufrufe) oder breiter **„Azure AI Developer"** (Built-in-ID
> `64702f94-c441-49e6-a78b-ef80e0188fee`). Ausfuehrender Benutzer braucht `Microsoft.Authorization/
> roleAssignments/write` auf der Foundry-Ressource (i. d. R. Owner/User Access Administrator dort —
> ggf. Besitzer der `EServiceSchmidt`-RG fragen, falls abweichend vom Backend-Deployer).

**Verifikation der Rolle:**
```powershell
az role assignment list --scope $FOUNDRY_ID --query "[?principalId=='$FUNC_PRINCIPAL_ID']" -o table
```
Leeres Ergebnis = Rolle fehlt → 401/403 beim Foundry-Call.

> **Stand 2026-07-01: Rolle IST gesetzt** — „Cognitive Services User" für die Function-App-MI
> (`7d78b6c4-cb91-40b4-b496-a6918d47a335`) exakt auf `personalink-resource`.
>
> ⚠️ **CLI-Bug-Workaround:** `az role assignment create/list --scope <resource-id>` wirft in dieser
> Umgebung (az v2.87) auf **Ressourcen-Scope** fälschlich `MissingSubscription` (RG-Scope und
> `az resource show` desselben Pfads funktionieren — reiner CLI-Bug, kein Berechtigungsproblem). Anlage
> daher über die Authorization-REST-API, die **exakt** auf dem Ressourcen-Scope bleibt (kein RG-weiter Grant):
> ```powershell
> $guid = [guid]::NewGuid()
> $body = '{"properties":{"roleDefinitionId":"/subscriptions/<SUB>/providers/Microsoft.Authorization/roleDefinitions/a97b65f3-24c7-4388-baec-2e87135dc908","principalId":"7d78b6c4-cb91-40b4-b496-a6918d47a335","principalType":"ServicePrincipal"}}'
> az rest --method put --url "https://management.azure.com$FOUNDRY_ID/providers/Microsoft.Authorization/roleAssignments/$guid`?api-version=2022-04-01" --body $body
> ```
>
> ⚠️ **Token-Audience (wichtig, sonst 401 trotz Rolle):** Der Foundry-Endpoint `*.services.ai.azure.com`
> validiert Tokens gegen die Audience **`https://ai.azure.com`** — NICHT `cognitiveservices.azure.com`.
> `engine/llm.py::_azure_ai_scope()` leitet das seit 2026-07-01 aus dem Host ab (Foundry→`ai.azure.com/.default`,
> klassisch `*.openai.azure.com`→`cognitiveservices.azure.com/.default`), Env-Override `AZURE_AI_TOKEN_SCOPE`.
> Der ältere Code mit fester `cognitiveservices`-Audience führte real zu HTTP 401 „audience is incorrect".

**Alternativ-Pfad ohne Entra-Rolle (Key-Vault-Secret statt Managed Identity):**
```powershell
# Mistral-Key NUR im Key Vault, nie im Repo/Klartext:
./set-keyvault-secret.ps1 -VaultName "<KEYVAULT-NAME>" -SecretName "azure-ai-key" -ExpiresInDays 90

# Als Key-Vault-Reference-App-Setting setzen (Function-MI hat bereits "Key Vault Secrets User" auf
# dem Vault aus modules/roles.bicep -> dieser Pfad braucht KEINE zusaetzliche Foundry-Rollenzuweisung):
$SECRET_URI = az keyvault secret show --vault-name "<KEYVAULT-NAME>" --name "azure-ai-key" --query "id" -o tsv
az functionapp config appsettings set --name "<FUNCTION-APP-NAME>" -g "<RG>" `
  --settings "AZURE_AI_KEY=@Microsoft.KeyVault(SecretUri=$SECRET_URI/)"
```
`engine/llm.py` (`call_azure_ai_inference`) faellt auf `azure_ai_key`/`AZURE_AI_KEY` zurueck, wenn der
Entra-Token-Provider nicht verfuegbar ist (s. Skill `eu-engine-cutover`).

### b) App-Settings umschalten (Redeploy ODER direktes CLI-Set)

**Variante 1 — Redeploy mit geaendertem Parameter** (empfohlen, haelt IaC/Realitaet synchron): in
`env/dev.bicepparam` bzw. `env/pilot.bicepparam` `aiProvider = 'azure_ai_inference'` setzen, dann
Schritt 2 erneut ausfuehren (`az deployment group create ...`).

**Variante 2 — Sofort-Switch ohne Redeploy** (z. B. fuer den A/B-Realtest, danach IaC nachziehen):
```powershell
az functionapp config appsettings set --name "<FUNCTION-APP-NAME>" -g "<RG>" --settings `
  "AI_PROVIDER=azure_ai_inference" `
  "AZURE_AI_BASE_URL=https://personalink-resource.services.ai.azure.com/api/projects/personalink/openai/v1/" `
  "AZURE_AI_DEPLOYMENT=Mistral-Large-3"
```
> **Re-Switch zurueck auf Anthropic** (Fallback, s. `docs/EU-Engine-Plan.md` Abschnitt 7):
> ```powershell
> az functionapp config appsettings set --name "<FUNCTION-APP-NAME>" -g "<RG>" --settings "AI_PROVIDER=anthropic"
> ```
> Kein Code-Redeploy noetig — reiner App-Setting-Wert (`backend/config.py` liest `AI_PROVIDER` aus Env).

### c) Funktionspruefung (funktionaler Nachweis, kein „Setting gesetzt" allein)

```powershell
# (1) App-Setting tatsaechlich aktiv (kein Secret-Wert enthalten):
az functionapp config appsettings list --name "<FUNCTION-APP-NAME>" -g "<RG>" `
  --query "[?name=='AI_PROVIDER' || name=='AZURE_AI_BASE_URL' || name=='AZURE_AI_DEPLOYMENT']" -o table

# (2) Realer /draft-Call gegen das deployte Backend liefert einen Mistral-Entwurf (kein 401/403/502):
curl -X POST "https://<functionAppHostName>/api/draft" -H "Authorization: Bearer <token>" -H "Content-Type: application/json" -d "{...}"
# 401/403 -> Foundry-Rolle fehlt/noch nicht propagiert (bis zu mehreren Minuten Propagationszeit nach
# role assignment create einplanen). 502 mit klarer Fehlermeldung -> s. engine/llm.py Fehlerbild, nicht stillschweigend auf Anthropic zurueckfallen.

# (3) Beleg "kein US-Call": Foundry-Endpoint-Host in Log/Trace gegenpruefen (Korrelations-ID, KEIN
# Mail-Inhalt) -- muss services.ai.azure.com (GWC) zeigen, nicht api.anthropic.com.
```
**DoD erfuellt, wenn:** App-Setting gesetzt, Rolle propagiert, `/draft` liefert einen Mistral-Entwurf
EU-resident — UND das A/B-Gate (WT-3) sowie die Compliance-Freigabe (WT-4) zusaetzlich vorliegen, bevor
echte Kundenmails verarbeitet werden duerfen (s. `infra/Datenfluss-AVV.md` Abschnitt 3).

---

## Schritt 8 — Frontend-Hosting: Add-in Static Website (WS-A)

Hostet das **Add-in-Frontend** (statische Dateien aus `addin/dist/`) dauerhaft per HTTPS — statt vom
Dev-Server (`npm start` → `https://localhost:3000`). Das Static-Website-Konto (`${namePrefix}${env}web…`)
ist Teil von `main.bicep` und wird mit Schritt 2 **mitdeployt**. **Frontend = nur statische HTML/JS/Icons,
KEINE Mail-Inhalte/PII** (Datenresidenz-Pflicht fuer Inhalte betrifft das Backend, nicht dieses Konto).

> Reihenfolge ist Henne-Ei: Der echte **Web-Endpoint** (→ `ADDIN_HOST`) steht erst **nach** Deploy +
> Static-Website-Aktivierung fest. Erst danach lassen sich `dist/` bauen/hochladen, CORS und der
> Entra-Redirect setzen.

Variablen aus den Deploy-Outputs (Schritt 2) bzw. Bestand:
```powershell
$RG      = "rg-emailassist-dev"
$ACCT    = "<staticSiteName>"      # Output staticSiteName aus Schritt 2
$FUNCAPP = "<FUNCTION-APP-NAME>"   # Output functionAppName aus Schritt 2
```

### 8a — Static-Website aktivieren (Data-Plane, NICHT im Bicep)
```powershell
az storage blob service-properties update `
  --account-name $ACCT `
  --static-website `
  --index-document taskpane.html `
  --404-document taskpane.html `
  --auth-mode login
```
> Das Konto ist **keyless** (`allowSharedKeyAccess:false`) → `--auth-mode login` (Entra) statt Account-Key.
> Falls die Data-Plane-Aktivierung per RBAC abgelehnt wird: alternativ im **Portal** unter
> *Storage account → Data management → Static website* aktivieren (Index- + Fehlerdokument `taskpane.html`).

### 8b — Web-Endpoint auslesen und `ADDIN_HOST` bilden
```powershell
$WEB = az storage account show --name $ACCT -g $RG --query "primaryEndpoints.web" -o tsv
# z. B. https://emailassistdevweb123abc.z1.web.core.windows.net/
$ADDIN_HOST = ([Uri]$WEB).Host    # Host OHNE Schema/Slash, z. B. emailassistdevweb123abc.z1.web.core.windows.net
$WEB; $ADDIN_HOST
```
> **`ADDIN_HOST` ist der erste Wert, der erst nach dem Deploy feststeht.** Er ist die Single Source of
> Truth fuer Manifest-Templates (`__ADDIN_HOST__`, WS-B) und MSAL-Redirect (WS-C).

### 8c — Frontend bauen + keyless hochladen
```powershell
# Prod-Build des Add-ins mit gesetztem ADDIN_HOST (WS-B/WS-C; aus addin/ heraus):
#   cd ..\..\addin ; <Build mit ADDIN_HOST=$ADDIN_HOST> ; cd ..\infra
# Dann keyless ins $web (aus dem Repo-Root ausfuehren; '$web' MUSS single-quoted sein, sonst expandiert PowerShell die Variable):
az storage blob upload-batch -s "addin/dist" -d '$web' --account-name $ACCT --auth-mode login
```

### 8d — Backend-CORS um den Host ergaenzen (App-Setting + Plattform-CORS)
```powershell
# (1) App-Setting CORS_ALLOWED_ORIGINS (Backend-Allowlist) — bestehende Origins ERHALTEN und anhaengen:
$cur = az functionapp config appsettings list --name $FUNCAPP -g $RG `
  --query "[?name=='CORS_ALLOWED_ORIGINS'].value | [0]" -o tsv
$new = if ([string]::IsNullOrEmpty($cur)) { "https://$ADDIN_HOST" } else { "$cur,https://$ADDIN_HOST" }
az functionapp config appsettings set --name $FUNCAPP -g $RG --settings "CORS_ALLOWED_ORIGINS=$new"

# (2) Plattform-CORS der Function App (Preflight/OPTIONS) zusaetzlich erlauben:
az functionapp cors add --name $FUNCAPP -g $RG --allowed-origins "https://$ADDIN_HOST"
```
> `backend/config.py` liest `CORS_ALLOWED_ORIGINS` als Komma-Allowlist (Wildcard `*` wird verworfen).
> Default ist `https://localhost:3000` — daher den Host **anhaengen**, nicht ersetzen, damit Dev weiter geht.

### 8e — Entra-SPA-Redirect ergaenzen (Verweis — gehoert graph-integrator/Entra)
Neue SPA-Redirect-URI **`https://<ADDIN_HOST>/dialog.html`** in der Add-in-Entra-App
(`79230494-f888-4252-8576-baf6e7445ce6`) registrieren (zusaetzlich zum bestehenden
`https://localhost:3000/dialog.html`). **Nicht** azure-platform-Revier — siehe `docs/Entra-App-Setup.md`
und Skill `addin-hosting`. Ohne diesen Redirect schlaegt der MSAL-Dialog-Fallback vom gehosteten Add-in fehl.

### Verification (WS-A)
- `https://<ADDIN_HOST>/taskpane.html` laedt direkt im Browser (gueltiges HTTPS).
- In Outlook (ohne `npm start`) laedt die Task-Pane vom Static-Host; „KI-Entwurf erstellen" laeuft
  End-to-End gegen das EU-Backend (CORS-Origin Host erlaubt); Auth-Popup nutzt `…/dialog.html`.

---

## Aufraeumen

```powershell
az group delete --name $RG --yes --no-wait
# Key Vault hat Purge-Protection (90 Tage Soft-Delete) — vollstaendiges Purge erst nach Ablauf moeglich.
```

---

## Fallback — Linux Consumption (Y1) statt Flex Consumption

Falls Flex Consumption in der Wunsch-Region fehlt: In `modules/functionapp.bicep` den `plan`-SKU auf
`Y1`/`Dynamic` (kind `functionapp`, `reserved: true`) umstellen und das `functionAppConfig`-Objekt
durch klassische App-Settings ersetzen (`FUNCTIONS_EXTENSION_VERSION=~4`, `FUNCTIONS_WORKER_RUNTIME=python`,
`linuxFxVersion=Python|3.11`). **Wichtig:** Klassisches Consumption braucht fuer die Content-Share einen
`WEBSITE_CONTENTAZUREFILECONNECTIONSTRING` **mit Storage-Key** → dann `allowSharedKeyAccess: true` in
`modules/storage.bicep`. Das schwaecht die keyless-Story; Flex Consumption ist daher bevorzugt.

---

## Was echte User-Aktion erfordert (Zusammenfassung)

| Aktion | Warum hier nicht ausfuehrbar |
|---|---|
| `winget install Microsoft.AzureCLI` | Azure CLI nicht installiert |
| `az login` + Subscription | Kein Azure-Login/keine Subscription in dieser Umgebung |
| `az deployment group create` | Realer Deploy braucht Subscription + RBAC |
| `register-backend-entra-app.ps1` | Schreibt in Entra-Tenant (Berechtigung noetig) |
| `set-keyvault-secret.ps1` | Setzt echten LLM-Key (Secret) im Vault |
| WS-A: Static-Website aktivieren + `dist/` hochladen (Schritt 8) | Data-Plane gegen reales Storage-Konto, braucht `az login` + Rolle |
| WS-A: `ADDIN_HOST` / CORS / Entra-Redirect setzen (Schritt 8) | Host steht erst nach Deploy fest; CORS/Entra-Schreibzugriff |
| **Provider auf EU umschalten** — `az role assignment create` auf der Foundry-Ressource | Cross-RG-Rollenzuweisung (Scope `EServiceSchmidt`), braucht Owner/User Access Administrator dort; **nur nach A/B-Gate** (s. Abschnitt „Provider auf EU umschalten") |
| **Provider auf EU umschalten** — `az functionapp config appsettings set AI_PROVIDER=azure_ai_inference` | Reale Umschaltung des Produktiv-Pfads; **nur nach A/B-Gate + Compliance-Freigabe** (`docs/EU-Engine-Plan.md`) |

> **Hinweis (2026-07-01):** Die obige Aussage „Diese Umgebung hat KEINEN Azure-Login" galt fuer
> fruehere Sitzungen ohne CLI. Die WT-2-Verifikation am 2026-07-01 lief in einer Sitzung **mit**
> `az login` (Subscription `Azure subscription 1`, Tenant PersonaLink) — `az resource show`,
> `az bicep build` und `az deployment group what-if` wurden **real ausgefuehrt** (s. Statusnotiz).
> Die obigen zwei neuen Zeilen bleiben dennoch bewusste User-/Azure-Aktionen: Sie aendern
> Produktionszustand (IAM-Rolle, aktiver LLM-Provider) und sind an das A/B-Gate gebunden — kein
> reines CLI-Verfuegbarkeitsproblem.
