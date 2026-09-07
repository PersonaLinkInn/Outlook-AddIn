// =====================================================================================
// WS-3 · EU-Hosting für EmailAssistant-Backend (azure-platform)
// Resource-Group-scoped Orchestrator: Function App (Flex Consumption, Python) + Key Vault
// + App Insights + System-Managed-Identity + Rollen-Zuweisungen.
//
// Datenresidenz: EU (Germany West Central, konsistent zur Mistral-DataZone aus Spike B).
// KEINE Secrets in dieser IaC. LLM-Keys werden out-of-band ins Key Vault gelegt
// (siehe infra/scripts/set-keyvault-secret.ps1) und zur Laufzeit per Managed Identity gezogen.
//
// Deploy:  az group create ... ; az deployment group create -f main.bicep -p env/<env>.bicepparam
// =====================================================================================

targetScope = 'resourceGroup'

// ------------------------------------------------------------------ Parameter
@description('Kurzname der Umgebung — steuert Naming, Tags und getrennte Vaults.')
@allowed([
  'dev'
  'pilot'
])
param environmentName string

@description('EU-Region. Default = Germany West Central (DE-Jurisdiktion, konsistent zur Mistral-DataZone). Alternativ Sweden Central. Beide EU-Data-Zone.')
@allowed([
  'germanywestcentral'
  'swedencentral'
])
param location string = 'germanywestcentral'

@description('Projekt-/Namenspräfix (klein, alphanumerisch).')
@minLength(3)
@maxLength(11)
param namePrefix string = 'emailassist'

@description('Entra-Tenant (Pilot). Quelle: docs/Entra-App-Setup.md.')
param tenantId string = 'd04b30c6-8122-4f1b-b1a7-588420b2be02'

@description('Audience (Application ID URI, z. B. api://<backend-app-id>, ODER die Backend-App-/Client-ID) gegen die das Backend eingehende Add-in-Tokens validiert. >>> MIT WS-4 (graph-integrator) ZU BESTAETIGEN <<<. Leer lassen, bis die Backend-Entra-App registriert ist (siehe scripts/register-backend-entra-app.ps1).')
param backendAudience string = ''

@description('Erwarteter Token-Issuer (v2.0). Default = Single-Tenant-Pilot. Fuer Multi-Tenant spaeter auf den /common- bzw. /organizations-Issuer umstellen.')
param expectedIssuer string = 'https://login.microsoftonline.com/${tenantId}/v2.0'

@description('Name des Key-Vault-Secrets mit dem aktiven LLM-Key (interim: Anthropic; EU-Engine-Key spaeter). Wert wird NICHT hier gesetzt.')
param llmKeySecretName string = 'llm-api-key'

@description('Object-ID eines Admins/einer Gruppe, die zusaetzlich "Key Vault Secrets Officer" erhaelt (zum Setzen/Rotieren von Secrets). Leer = ueberspringen (dann via az-CLI-Identitaet rotieren, siehe Runbook).')
param secretsAdminObjectId string = ''

@description('WS-A: Object-ID des Frontend-Deployers (User/Gruppe/SP), der per "Storage Blob Data Contributor" keyless ins $web des Static-Website-Kontos hochlaedt. Leer = es wird secretsAdminObjectId verwendet (i. d. R. dieselbe Deploy-Identitaet).')
param frontendDeployerObjectId string = ''

@description('Maximale Instanzzahl (Flex Consumption).')
@minValue(1)
@maxValue(1000)
param maxInstanceCount int = 40

@description('Instanz-Speicher (MB) fuer Flex Consumption.')
@allowed([
  512
  2048
  4096
])
param instanceMemoryMB int = 2048

@description('LLM-Provider-Auswahl: "anthropic" (Default/Standard, US-Interim) oder "azure_ai_inference" (EU-residente Mistral-Engine ueber Azure AI Foundry, DataZone Germany West Central). App-Setting-gesteuert, kein Code-Hardcode. Anthropic bleibt Standard, bis das EU-Gate faellt (s. docs/EU-Engine-Plan.md). Umschalten: infra/Deploy-Runbook.md "Provider auf EU umschalten".')
@allowed([
  'anthropic'
  'azure_ai_inference'
  'bedrock'
])
param aiProvider string = 'anthropic'

@description('Foundry-Projekt-Endpoint (OpenAI-SDK-kompatibel, base_url) fuer den EU-Provider. Bekannter Wert (Mistral-Large-3, DataZone GWC): https://personalink-resource.services.ai.azure.com/api/projects/personalink/openai/v1/ -- s. env/*.bicepparam. Nur wirksam wenn aiProvider=azure_ai_inference.')
param azureAiBaseUrl string = ''

@description('Foundry-Deployment-/Model-Name fuer den EU-Provider, z. B. Mistral-Large-3. Nur wirksam wenn aiProvider=azure_ai_inference.')
param azureAiDeployment string = ''

@description('Amazon-Bedrock-Runtime-Region fuer den Provider "bedrock". DSGVO: EU-Region (z. B. eu-central-1 Frankfurt). Nur wirksam wenn aiProvider=bedrock; backend/config.py sperrt eine Nicht-EU-Region im Cloud-Betrieb fail-closed.')
param bedrockRegion string = 'eu-central-1'

@description('Amazon-Bedrock-Modell-/Inferenzprofil-ID fuer den Provider "bedrock" (EU-Profil "eu.anthropic.claude-..."). Ermitteln via: aws bedrock list-inference-profiles --region eu-central-1. Nur wirksam wenn aiProvider=bedrock.')
param bedrockModelId string = ''

@description('Key-Vault-Secret-NAME des Bedrock-API-Keys (Bearer-Token). WERT separat ins Key Vault legen (set-keyvault-secret.ps1), Managed Identity liest zur Laufzeit. Nur wirksam wenn aiProvider=bedrock.')
param bedrockApiKeySecretName string = ''

@description('Zwei-Modell-Split: guenstiges EU-Inferenzprofil fuer die Vorstufen (categorize/summary/tasks), z. B. "eu.anthropic.claude-haiku-...". LEER = alle Aufrufe laufen auf bedrockModelId. Der eu.-Guard gilt auch hier.')
param bedrockModelIdFast string = ''

@description('Prompt-Caching des statischen Wissensbasis-Blocks (Mailinhalt wird nie gecacht). DEFAULT false -- gegen echtes Bedrock noch nicht verifiziert; erst nach einem erfolgreichen Live-Call auf true setzen.')
param bedrockPromptCache bool = false

// ------------------------------------------------------------------ Naming / Tags
var suffix = uniqueString(resourceGroup().id, environmentName)
var suffix6 = take(suffix, 6)

var tags = {
  project: 'EmailAssistant-AddIn'
  workstream: 'WS-3-infra'
  environment: environmentName
  dataResidency: 'EU'
  managedBy: 'bicep'
}

// Storage + Key Vault: max 24 Zeichen, nur alphanumerisch (KV erlaubt zusaetzlich Bindestriche) -> ohne Bindestriche bilden und clampen.
var storageName = toLower(take('${namePrefix}${environmentName}st${suffix6}', 24))
// WS-A: dediziertes Static-Website-Konto fuers Add-in-Frontend (max 24, lowercase, ohne Bindestriche). 'pilot' wuerde 25 Zeichen erreichen -> take(...,24) clampt.
var staticSiteName = toLower(take('${namePrefix}${environmentName}web${suffix6}', 24))
var keyVaultName = toLower(take('${namePrefix}${environmentName}kv${suffix}', 24))
var functionAppName = toLower('${namePrefix}-${environmentName}-func-${suffix6}')
var planName = '${namePrefix}-${environmentName}-plan'
var logAnalyticsName = '${namePrefix}-${environmentName}-log'
var appInsightsName = '${namePrefix}-${environmentName}-appi'
var deployContainerName = 'app-package'

// ------------------------------------------------------------------ Module: Monitoring (Log Analytics + App Insights)
module monitoring 'modules/monitoring.bicep' = {
  name: 'monitoring'
  params: {
    location: location
    tags: tags
    logAnalyticsName: logAnalyticsName
    appInsightsName: appInsightsName
  }
}

// ------------------------------------------------------------------ Module: Key Vault (RBAC, keine Secrets im Code)
module keyVault 'modules/keyvault.bicep' = {
  name: 'keyvault'
  params: {
    location: location
    tags: tags
    keyVaultName: keyVaultName
    tenantId: tenantId
  }
}

// ------------------------------------------------------------------ Module: Storage (identity-based, Shared-Key deaktiviert)
module storage 'modules/storage.bicep' = {
  name: 'storage'
  params: {
    location: location
    tags: tags
    storageName: storageName
    deployContainerName: deployContainerName
  }
}

// ------------------------------------------------------------------ Module: Static-Website-Hosting fuers Add-in-Frontend (WS-A)
module staticSite 'modules/staticsite.bicep' = {
  name: 'staticsite'
  params: {
    location: location
    tags: tags
    staticSiteName: staticSiteName
    // Frontend-Deployer = secretsAdminObjectId, sofern nicht separat gesetzt (i. d. R. dieselbe Deploy-Identitaet).
    deployerObjectId: empty(frontendDeployerObjectId) ? secretsAdminObjectId : frontendDeployerObjectId
  }
}

// ------------------------------------------------------------------ Module: Function App (Flex Consumption, Python)
module functionApp 'modules/functionapp.bicep' = {
  name: 'functionapp'
  params: {
    location: location
    tags: tags
    functionAppName: functionAppName
    planName: planName
    storageAccountName: storage.outputs.storageName
    storageBlobEndpoint: storage.outputs.primaryBlobEndpoint
    deployContainerName: deployContainerName
    appInsightsConnectionString: monitoring.outputs.appInsightsConnectionString
    keyVaultUri: keyVault.outputs.keyVaultUri
    llmKeySecretName: llmKeySecretName
    backendAudience: backendAudience
    expectedIssuer: expectedIssuer
    tenantId: tenantId
    maxInstanceCount: maxInstanceCount
    instanceMemoryMB: instanceMemoryMB
    aiProvider: aiProvider
    azureAiBaseUrl: azureAiBaseUrl
    azureAiDeployment: azureAiDeployment
    bedrockRegion: bedrockRegion
    bedrockModelId: bedrockModelId
    bedrockApiKeySecretName: bedrockApiKeySecretName
    bedrockModelIdFast: bedrockModelIdFast
    bedrockPromptCache: bedrockPromptCache
  }
}

// ------------------------------------------------------------------ Module: Rollen-Zuweisungen fuer die Managed Identity
module roles 'modules/roles.bicep' = {
  name: 'roleassignments'
  params: {
    keyVaultName: keyVault.outputs.keyVaultName
    storageAccountName: storage.outputs.storageName
    functionPrincipalId: functionApp.outputs.principalId
    secretsAdminObjectId: secretsAdminObjectId
  }
}

// ------------------------------------------------------------------ Outputs
@description('Name der Function App (fuer Deploy/Smoke-Test).')
output functionAppName string = functionApp.outputs.functionAppName

@description('Default-Hostname der Function App (https). Health: https://<host>/api/health.')
output functionAppHostName string = functionApp.outputs.defaultHostName

@description('Key-Vault-URI — Backend zieht Secrets per DefaultAzureCredential.')
output keyVaultUri string = keyVault.outputs.keyVaultUri

@description('Key-Vault-Name (zum Setzen/Rotieren von Secrets).')
output keyVaultName string = keyVault.outputs.keyVaultName

@description('Principal-ID der System-Managed-Identity der Function App.')
output functionPrincipalId string = functionApp.outputs.principalId

@description('App-Insights-Name.')
output appInsightsName string = monitoring.outputs.appInsightsName

@description('WS-A: Name des Static-Website-Kontos fuers Add-in-Frontend (fuer Aktivierung/Upload im Runbook).')
output staticSiteName string = staticSite.outputs.staticSiteName

@description('WS-A: Web-Endpoint des Static-Website-Kontos. Basis fuer ADDIN_HOST (Host ohne Schema). Inhalte erst nach Static-Website-Aktivierung (Data-Plane, Runbook).')
output staticSiteWebEndpoint string = staticSite.outputs.staticSiteWebEndpoint
