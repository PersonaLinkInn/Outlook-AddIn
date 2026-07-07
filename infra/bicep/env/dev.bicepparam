using '../main.bicep'

// ----- Umgebung DEV (Entwicklung / nur synthetische bzw. anonymisierte Daten) -----
param environmentName = 'dev'
param location = 'germanywestcentral'
param namePrefix = 'emailassist'

// Entra-Tenant (Pilot-Tenant aus docs/Entra-App-Setup.md). Fuer einen separaten Dev-Tenant hier ueberschreiben.
param tenantId = 'd04b30c6-8122-4f1b-b1a7-588420b2be02'

// >>> MIT WS-4 (graph-integrator) ZU BESTAETIGEN <<<
// Audience der Backend-Entra-App. Erst nach scripts/register-backend-entra-app.ps1 setzen,
// z. B. 'api://<backend-app-id>'. Leer = Token-Validierung im Backend lehnt ab (fail-closed).
param backendAudience = 'api://7a7936e4-a82c-4798-9cf4-47c81b0cc3dd'

// Name des Key-Vault-Secrets mit dem aktiven LLM-Key (interim Anthropic). Wert wird NICHT hier gesetzt.
param llmKeySecretName = 'llm-api-key'

// Optional: Object-ID des Deploy-Admins/-Gruppe fuer "Key Vault Secrets Officer".
param secretsAdminObjectId = '2e6121f3-f03c-40d9-8491-6e41a752a2f9'

// WS-A (Frontend-Hosting): Object-ID des Deployers fuer "Storage Blob Data Contributor" auf dem $web-Konto
// (keyless Upload via az ... --auth-mode login). Leer = secretsAdminObjectId wird verwendet (hier: derselbe Deployer).
param frontendDeployerObjectId = ''

// Klein dimensioniert fuer Dev.
param maxInstanceCount = 10
param instanceMemoryMB = 2048

// ----- EU-Engine-Cutover (WT-2, docs/EU-Engine-Plan.md) -----
// T7 (Gesamtreview 2026-07-07): IaC-Drift geschlossen -- die REAL deployte Dev-App
// laeuft seit dem Cutover 2026-07-01 auf 'azure_ai_inference' (EU-Mistral via
// Foundry, per App-Setting gesetzt); dieser Parameter spiegelt jetzt den Ist-Zustand.
// Anthropic bleibt als Fallback jederzeit ueber AI_PROVIDER=anthropic schaltbar.
// 🔒 Unabhaengig davon gilt die Daten-Sperre: nur synthetische/anonymisierte Mails,
// bis das menschliche A/B-Scoring (T1/E1) dokumentiert bestanden ist.
param aiProvider = 'azure_ai_inference'
param azureAiBaseUrl = 'https://personalink-resource.services.ai.azure.com/api/projects/personalink/openai/v1/'
param azureAiDeployment = 'Mistral-Large-3'
