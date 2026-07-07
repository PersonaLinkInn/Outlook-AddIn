<#
.SYNOPSIS
  Registriert die Backend-Entra-App (API) fuer EmailAssistant und legt einen App-Scope
  "access_as_user" an, gegen den eingehende Add-in-Tokens validiert werden.

.BESCHREIBUNG
  WS-3 (azure-platform). Die Backend-App ist eine eigene Registrierung mit einem
  Application-ID-URI (api://<app-id>) = AUDIENCE fuer die Token-Validierung im Backend.
  Multi-Tenant baulich vorbereitet: -SignInAudience steuerbar; Default Single-Tenant (Pilot).

  >>> AUDIENCE/SCOPE MIT WS-4 (graph-integrator) ABSTIMMEN. <<<
  Annahme dieses Skripts (zu bestaetigen):
    - Audience            = api://<backend-app-id>   (Application-ID-URI)
    - Delegierter Scope   = access_as_user
    - Add-in (Client 79230494-f888-4252-8576-baf6e7445ce6) erhaelt PreAuthorization auf diesen Scope
      (kein separater Consent-Klick fuer den Nutzer).

  KEIN Client-Secret/Zertifikat wird hier erzeugt. Wird On-Behalf-Of (OBO) noetig (Backend ruft Graph),
  Secret/Zertifikat separat anlegen und SOFORT ins Key Vault (set-keyvault-secret.ps1) - NIE ins Repo.

.VORAUSSETZUNG
  Azure CLI installiert (winget install Microsoft.AzureCLI) und 'az login' im Ziel-Tenant.
  Berechtigung zum Anlegen von App-Registrierungen (Application Administrator o. ae.).

.BEISPIEL
  ./register-backend-entra-app.ps1 -DisplayName "EmailAssistant Backend API (Pilot)" `
      -AddInClientId "79230494-f888-4252-8576-baf6e7445ce6"
#>

[CmdletBinding()]
param(
  [string] $DisplayName = "EmailAssistant Backend API (Pilot)",

  # Add-in-Client-App (Spike A) - erhaelt PreAuthorization auf den Backend-Scope.
  [string] $AddInClientId = "79230494-f888-4252-8576-baf6e7445ce6",

  # Single-Tenant (Pilot) oder Multi-Tenant baulich vorbereiten.
  [ValidateSet("AzureADMyOrg", "AzureADMultipleOrgs")]
  [string] $SignInAudience = "AzureADMyOrg",

  [string] $ScopeName = "access_as_user"
)

$ErrorActionPreference = "Stop"

Write-Host "==> Lege Backend-App-Registrierung an: $DisplayName" -ForegroundColor Cyan

# 1) App-Registrierung anlegen (v2-Token erzwingen: requestedAccessTokenVersion = 2)
$app = az ad app create `
  --display-name $DisplayName `
  --sign-in-audience $SignInAudience `
  --query "{appId:appId, id:id}" -o json | ConvertFrom-Json

$appId = $app.appId
$objectId = $app.id
Write-Host "    appId   = $appId"
Write-Host "    objectId= $objectId"

# 2) Application-ID-URI setzen = Audience fuer Token-Validierung
$identifierUri = "api://$appId"
az ad app update --id $appId --identifier-uris $identifierUri | Out-Null
Write-Host "    Application-ID-URI (AUDIENCE) = $identifierUri" -ForegroundColor Green

# 3) Delegierten Scope "access_as_user" anlegen + v2-Token erzwingen (Graph-API-Patch)
$scopeId = [guid]::NewGuid().ToString()
$apiPatch = @{
  requestedAccessTokenVersion = 2
  oauth2PermissionScopes = @(
    @{
      id = $scopeId
      adminConsentDisplayName = "EmailAssistant-Backend im Namen des Nutzers aufrufen"
      adminConsentDescription = "Erlaubt dem Add-in, die EmailAssistant-Backend-API (draft/summary/tasks) im Namen des angemeldeten Nutzers aufzurufen."
      userConsentDisplayName  = "EmailAssistant-Backend in Ihrem Namen aufrufen"
      userConsentDescription  = "Erlaubt dem Add-in, die EmailAssistant-Backend-API in Ihrem Namen aufzurufen."
      value = $ScopeName
      type  = "User"
      isEnabled = $true
    }
  )
} | ConvertTo-Json -Depth 6

$tmp = New-TemporaryFile
# az erwartet die JSON-Datei mit @-Praefix
Set-Content -Path $tmp -Value "{`"api`": $apiPatch}" -Encoding utf8
az ad app update --id $appId --set "api=@$tmp" 2>$null
# Fallback ueber Graph, falls --set die verschachtelte Struktur nicht akzeptiert:
az rest --method PATCH `
  --uri "https://graph.microsoft.com/v1.0/applications/$objectId" `
  --headers "Content-Type=application/json" `
  --body "{`"api`": $apiPatch}" | Out-Null
Remove-Item $tmp -Force
Write-Host "    Scope angelegt: $identifierUri/$ScopeName" -ForegroundColor Green

# 4) PreAuthorization: Add-in-Client darf den Scope ohne separaten Consent nutzen
$preAuth = @{
  api = @{
    preAuthorizedApplications = @(
      @{
        appId = $AddInClientId
        delegatedPermissionIds = @($scopeId)
      }
    )
  }
} | ConvertTo-Json -Depth 6
az rest --method PATCH `
  --uri "https://graph.microsoft.com/v1.0/applications/$objectId" `
  --headers "Content-Type=application/json" `
  --body $preAuth | Out-Null
Write-Host "    PreAuthorization fuer Add-in-Client $AddInClientId gesetzt" -ForegroundColor Green

# 5) Service Principal sicherstellen (fuer Token-Ausstellung im Tenant)
az ad sp create --id $appId 2>$null | Out-Null

Write-Host ""
Write-Host "==> FERTIG. Naechste Schritte:" -ForegroundColor Cyan
Write-Host "    1) Bicep-Param 'backendAudience' setzen auf:  $identifierUri"
Write-Host "       (env/dev.bicepparam bzw. env/pilot.bicepparam)"
Write-Host "    2) Add-in-Code (WS-4/addin): Token mit Scope  $identifierUri/$ScopeName  anfordern."
Write-Host "    3) Werte mit graph-integrator (WS-4) gegen den Token-Vertrag abgleichen."
Write-Host ""
Write-Host "    AUDIENCE   = $identifierUri"      -ForegroundColor Yellow
Write-Host "    SCOPE      = $identifierUri/$ScopeName" -ForegroundColor Yellow
Write-Host "    BACKEND_APP_ID = $appId"          -ForegroundColor Yellow
