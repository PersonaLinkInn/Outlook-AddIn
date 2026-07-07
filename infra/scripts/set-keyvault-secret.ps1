<#
.SYNOPSIS
  Legt den LLM-Key als Key-Vault-Secret an bzw. ROTIERT ihn (neue Version).

.BESCHREIBUNG
  WS-3 (azure-platform). Der Schluessel wird NIE im Repo, in App-Settings-Klartext oder in Logs
  abgelegt. Das Backend zieht ihn zur Laufzeit per Managed Identity (DefaultAzureCredential) aus
  dem Key Vault (App-Settings KEY_VAULT_URI + LLM_KEY_SECRET_NAME).

  ROTATION:
  - 'az keyvault secret set' erzeugt automatisch eine NEUE Version; die alte bleibt (deaktivierbar).
  - Das Backend liest immer die aktuelle Version -> kein Redeploy noetig.
  - Empfehlung: Rotation z. B. quartalsweise; -ExpiresInDays setzt ein Ablaufdatum (Reminder).

  Der ausfuehrende Benutzer/SP braucht die Rolle "Key Vault Secrets Officer" auf dem Vault
  (siehe -secretsAdminObjectId in main.bicep ODER manuell via az role assignment).

.VORAUSSETZUNG
  Azure CLI installiert (winget install Microsoft.AzureCLI) und 'az login'.

.BEISPIEL (interaktiv, Key wird NICHT in der History sichtbar)
  ./set-keyvault-secret.ps1 -VaultName "emailassistdevkvxxxx" -SecretName "llm-api-key"

.BEISPIEL (Ablaufdatum fuer Rotations-Reminder)
  ./set-keyvault-secret.ps1 -VaultName "emailassistpilotkvyyyy" -SecretName "llm-api-key" -ExpiresInDays 90
#>

[CmdletBinding()]
param(
  [Parameter(Mandatory = $true)] [string] $VaultName,
  [string] $SecretName = "llm-api-key",
  [int] $ExpiresInDays = 0
)

$ErrorActionPreference = "Stop"

# Key sicher abfragen (nicht als Parameter -> taucht nicht in Shell-History/Prozessliste auf)
$secure = Read-Host -AsSecureString -Prompt "LLM-API-Key eingeben (Eingabe wird verborgen)"
$bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
$plain = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr)
[Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)

if ([string]::IsNullOrWhiteSpace($plain)) {
  throw "Kein Key eingegeben - abgebrochen."
}

$setArgs = @(
  "keyvault", "secret", "set",
  "--vault-name", $VaultName,
  "--name", $SecretName,
  "--value", $plain,
  "--output", "none"
)

if ($ExpiresInDays -gt 0) {
  $expiry = (Get-Date).ToUniversalTime().AddDays($ExpiresInDays).ToString("yyyy-MM-ddTHH:mm:ssZ")
  $setArgs += @("--expires", $expiry)
}

az @setArgs
$plain = $null  # Klartext im Speicher loeschen

Write-Host "==> Secret '$SecretName' in Vault '$VaultName' gesetzt (neue Version)." -ForegroundColor Green
Write-Host "    Backend liest es zur Laufzeit per Managed Identity - kein Redeploy noetig."
if ($ExpiresInDays -gt 0) {
  Write-Host "    Ablauf gesetzt in $ExpiresInDays Tagen (Rotations-Reminder)."
}
Write-Host ""
Write-Host "    Pruefen (Metadaten, NICHT der Wert):" -ForegroundColor Cyan
Write-Host "    az keyvault secret show --vault-name $VaultName --name $SecretName --query 'attributes' -o jsonc"
