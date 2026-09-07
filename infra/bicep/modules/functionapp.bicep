// Azure Function App — Flex Consumption (FC1), Python 3.11, System-Managed-Identity.
// Keyless: AzureWebJobsStorage und Deployment ueber Managed Identity (kein Storage-Key, keine Content-Share).
// LLM-Key wird NICHT als App-Setting gesetzt — das Backend zieht ihn zur Laufzeit aus dem Key Vault
// (KEY_VAULT_URI + LLM_KEY_SECRET_NAME, DefaultAzureCredential). Rotation ohne Redeploy moeglich.

@description('EU-Region.')
param location string

@description('Ressourcen-Tags.')
param tags object

@description('Name der Function App (global eindeutig).')
param functionAppName string

@description('Name des Flex-Consumption-Plans.')
param planName string

@description('Name des Storage Accounts (keyless).')
param storageAccountName string

@description('Primary-Blob-Endpoint des Storage Accounts (mit abschliessendem /).')
param storageBlobEndpoint string

@description('Container fuer das Deployment-Package.')
param deployContainerName string

@description('App-Insights-Connection-String.')
param appInsightsConnectionString string

@description('Key-Vault-URI (Backend zieht Secrets per Managed Identity).')
param keyVaultUri string

@description('Name des Key-Vault-Secrets mit dem LLM-Key.')
param llmKeySecretName string

@description('Audience fuer Token-Validierung (mit WS-4 zu bestaetigen).')
param backendAudience string

@description('Erwarteter Token-Issuer (v2.0).')
param expectedIssuer string

@description('Entra-Tenant-ID.')
param tenantId string

@description('Maximale Instanzzahl (Flex Consumption).')
param maxInstanceCount int

@description('Instanz-Speicher (MB).')
param instanceMemoryMB int

@description('LLM-Provider-Auswahl: "anthropic" (Default, US-Interim) oder "azure_ai_inference" (EU-residente Mistral-Engine ueber Azure AI Foundry, DataZone Germany West Central). Rein App-Setting-gesteuert -- KEIN Code-Branch-Hardcode. Umschalten siehe infra/Deploy-Runbook.md Abschnitt "Provider auf EU umschalten".')
@allowed([
  'anthropic'
  'azure_ai_inference'
  'bedrock'
])
param aiProvider string = 'anthropic'

@description('Foundry-Projekt-Endpoint (OpenAI-SDK-kompatibel, base_url) fuer den EU-Provider. Nur wirksam wenn aiProvider=azure_ai_inference; bei aiProvider=anthropic folgenlos gesetzt (vorbereitet, nicht aktiv).')
param azureAiBaseUrl string = ''

@description('Foundry-Deployment-/Model-Name fuer den EU-Provider (z. B. Mistral-Large-3). Nur wirksam wenn aiProvider=azure_ai_inference.')
param azureAiDeployment string = ''

@description('Amazon-Bedrock-Runtime-Region fuer den Provider "bedrock". DSGVO: EU-Region waehlen (z. B. eu-central-1 Frankfurt). Nur wirksam wenn aiProvider=bedrock.')
param bedrockRegion string = 'eu-central-1'

@description('Amazon-Bedrock-Modell-/Inferenzprofil-ID fuer den Provider "bedrock", z. B. EU-Profil "eu.anthropic.claude-...". Nur wirksam wenn aiProvider=bedrock.')
param bedrockModelId string = ''

@description('Key-Vault-Secret-NAME des Bedrock-API-Keys (Bearer-Token). Der WERT wird NICHT hier gesetzt, sondern separat ins Key Vault gelegt (set-keyvault-secret.ps1); die Managed Identity liest ihn zur Laufzeit. Nur wirksam wenn aiProvider=bedrock.')
param bedrockApiKeySecretName string = ''

@description('Zwei-Modell-Split: guenstiges EU-Inferenzprofil fuer die Vorstufen (categorize/summary/tasks). LEER = alles laeuft auf bedrockModelId.')
param bedrockModelIdFast string = ''

@description('Prompt-Caching des statischen Wissensbasis-Blocks. DEFAULT false (gegen echtes Bedrock noch nicht verifiziert).')
param bedrockPromptCache bool = false

resource plan 'Microsoft.Web/serverfarms@2023-12-01' = {
  name: planName
  location: location
  tags: tags
  sku: {
    name: 'FC1'
    tier: 'FlexConsumption'
  }
  kind: 'functionapp'
  properties: {
    reserved: true
  }
}

resource functionApp 'Microsoft.Web/sites@2023-12-01' = {
  name: functionAppName
  location: location
  tags: tags
  kind: 'functionapp,linux'
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    serverFarmId: plan.id
    httpsOnly: true
    functionAppConfig: {
      deployment: {
        storage: {
          type: 'blobContainer'
          value: '${storageBlobEndpoint}${deployContainerName}'
          authentication: {
            // Deployment-Package wird per System-Managed-Identity geladen (kein Storage-Key).
            type: 'SystemAssignedIdentity'
          }
        }
      }
      scaleAndConcurrency: {
        maximumInstanceCount: maxInstanceCount
        instanceMemoryMB: instanceMemoryMB
      }
      runtime: {
        name: 'python'
        version: '3.11'
      }
    }
    siteConfig: {
      minTlsVersion: '1.2'
      ftpsState: 'Disabled'
      http20Enabled: true
      appSettings: [
        {
          // Identity-based: kein Connection-String, nur der Account-Name. Rolle: Storage Blob Data Owner (roles.bicep).
          name: 'AzureWebJobsStorage__accountName'
          value: storageAccountName
        }
        {
          name: 'APPLICATIONINSIGHTS_CONNECTION_STRING'
          value: appInsightsConnectionString
        }
        {
          // Backend zieht den LLM-Key zur Laufzeit: DefaultAzureCredential gegen KEY_VAULT_URI, Secret = LLM_KEY_SECRET_NAME.
          name: 'KEY_VAULT_URI'
          value: keyVaultUri
        }
        {
          name: 'LLM_KEY_SECRET_NAME'
          value: llmKeySecretName
        }
        {
          // Token-Validierung (Issuer/Audience). Audience MIT WS-4 zu bestaetigen.
          name: 'BACKEND_AUDIENCE'
          value: backendAudience
        }
        {
          name: 'EXPECTED_ISSUER'
          value: expectedIssuer
        }
        {
          name: 'AZURE_TENANT_ID'
          value: tenantId
        }
        {
          // Deploy-Region als Env-Var: backend/config.py liest REGION (Default local-dev) -> /health zeigt die echte EU-Region.
          // Name REGION mit WC-2 (engine-extractor) abgestimmt; Wert = location-Param (z. B. germanywestcentral).
          name: 'REGION'
          value: location
        }
        {
          // Provider-Switch (kein Hardcode): backend/config.py liest AI_PROVIDER, Default 'anthropic'.
          // EU-Umschaltung = Redeploy mit aiProvider='azure_ai_inference' ODER
          // az functionapp config appsettings set (s. Deploy-Runbook "Provider auf EU umschalten").
          name: 'AI_PROVIDER'
          value: aiProvider
        }
        {
          // Foundry-base_url fuer den EU-Provider (engine/llm.py call_azure_ai_inference). Nur wirksam
          // wenn AI_PROVIDER=azure_ai_inference; ansonsten ungenutzt gesetzt (vorbereitet, nicht aktiv).
          name: 'AZURE_AI_BASE_URL'
          value: azureAiBaseUrl
        }
        {
          // Foundry-Deployment/Model fuer den EU-Provider, z. B. Mistral-Large-3.
          name: 'AZURE_AI_DEPLOYMENT'
          value: azureAiDeployment
        }
        {
          // Amazon Bedrock (Provider 'bedrock'): Runtime-Region. Nur wirksam wenn
          // AI_PROVIDER=bedrock; sonst vorbereitet gesetzt (nicht aktiv). DSGVO:
          // EU-Region -> backend/config.py sperrt Nicht-EU-Region fail-closed.
          name: 'BEDROCK_REGION'
          value: bedrockRegion
        }
        {
          // Bedrock-Modell-/Inferenzprofil-ID (z. B. eu.anthropic.claude-...).
          name: 'BEDROCK_MODEL_ID'
          value: bedrockModelId
        }
        {
          // Key-Vault-Secret-NAME des Bedrock-API-Keys (Bearer). Der Key selbst
          // kommt zur Laufzeit per Managed Identity aus dem Key Vault
          // (backend.config.resolve_bedrock_key), NICHT als Klartext-App-Setting.
          name: 'BEDROCK_API_KEY_SECRET_NAME'
          value: bedrockApiKeySecretName
        }
        {
          // Zwei-Modell-Split: guenstiges Modell fuer die Vorstufen
          // (categorize/summary/tasks). LEER -> alles auf BEDROCK_MODEL_ID.
          name: 'BEDROCK_MODEL_ID_FAST'
          value: bedrockModelIdFast
        }
        {
          // Prompt-Caching des statischen Wissensbasis-Blocks. Mailinhalte
          // stehen im User-Turn und werden nie gecacht (CLAUDE.md Regel 7).
          // DEFAULT AUS bis zum ersten verifizierten Bedrock-Live-Call.
          name: 'BEDROCK_PROMPT_CACHE'
          value: string(bedrockPromptCache)
        }
      ]
    }
  }
}

output functionAppName string = functionApp.name
output defaultHostName string = functionApp.properties.defaultHostName
output principalId string = functionApp.identity.principalId
