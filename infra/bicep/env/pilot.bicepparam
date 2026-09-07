using '../main.bicep'

// ----- Umgebung PILOT (erster echter Tenant) -----
// ACHTUNG (Compliance-Gate): Echte Kundenmails erst, wenn das menschliche A/B-Scoring
// (EU >= Baseline, T1/E1) UND die DSFA (E2) dokumentiert bestanden sind -- s.
// docs/Pilot-Restliste.md + docs/SESSION-HANDOFF.md. Die Engine selbst ist seit dem
// Cutover 2026-07-01 EU-resident (azure_ai_inference / Mistral via Foundry GWC).
param environmentName = 'pilot'
param location = 'germanywestcentral'
param namePrefix = 'emailassist'

param tenantId = 'd04b30c6-8122-4f1b-b1a7-588420b2be02'

// >>> MIT WS-4 (graph-integrator) ZU BESTAETIGEN <<<  (z. B. 'api://<backend-app-id>')
param backendAudience = ''

param llmKeySecretName = 'llm-api-key'
param secretsAdminObjectId = ''

// WS-A (Frontend-Hosting): Object-ID des Deployers fuer "Storage Blob Data Contributor" auf dem $web-Konto
// (keyless Upload). Leer = secretsAdminObjectId wird verwendet. Vor Pilot-Deploy die Deploy-Identitaet eintragen.
param frontendDeployerObjectId = ''

param maxInstanceCount = 40
param instanceMemoryMB = 2048

// ----- EU-Engine-Cutover (WT-2, docs/EU-Engine-Plan.md) -----
// T7 (Gesamtreview 2026-07-07): Pilot startet DIREKT auf der EU-residenten Engine
// ('azure_ai_inference' = Mistral via Foundry GWC, wie dev seit 2026-07-01). Ein
// US-Anthropic-Default waere fuer den Pilot-Tenant fail-open gegen die EU-Daten-
// residenz (backend/config.py verweigert in Azure zusaetzlich den Start ohne
// expliziten AI_PROVIDER). Anthropic bleibt als schaltbarer Fallback erhalten.
param aiProvider = 'azure_ai_inference'
param azureAiBaseUrl = 'https://personalink-resource.services.ai.azure.com/api/projects/personalink/openai/v1/'
param azureAiDeployment = 'Mistral-Large-3'

// ----- Amazon Bedrock (AWS) -- Alternativ-Provider, vorbereitet (nicht aktiv) -----
// Aktivieren: aiProvider = 'bedrock', bedrockModelId auf ein EU-Inferenzprofil
// (eu.anthropic.*), Bedrock-API-Key als Key-Vault-Secret 'bedrock-api-key' ablegen.
// DSGVO: EU-Region Pflicht (Guard fail-closed). AVV mit AWS in die AVV-Kette.
param bedrockRegion = 'eu-central-1'
param bedrockModelId = ''
param bedrockApiKeySecretName = 'bedrock-api-key'
// Zwei-Modell-Split: guenstiges Modell fuer die Vorstufen (categorize/summary/
// tasks). LEER = alles laeuft auf bedrockModelId (rueckwaertskompatibel).
param bedrockModelIdFast = ''
// Prompt-Caching des statischen Wissensbasis-Blocks: AUS, bis ein realer
// Bedrock-Call den cachePoint bestaetigt hat (docs/Bedrock-Pivot-Plan.md).
param bedrockPromptCache = false
