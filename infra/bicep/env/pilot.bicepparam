using '../main.bicep'

// ----- Umgebung PILOT (erster echter Tenant) -----
// ACHTUNG (Compliance-Blocker, Phase 0): Solange die Interim-Engine der US-Anthropic-Pfad ist,
// duerfen hier KEINE echten Kundenmails verarbeitet werden. Vor Pilot mit echten Mails muss eine
// EU-residente Engine scharf geschaltet sein (siehe infra/Datenfluss-AVV.md + docs/SESSION-HANDOFF.md).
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
// Provider bleibt 'anthropic' (Standard), solange die "nur synthetische/anonymisierte Mails"-Sperre
// gilt (s. Kommentar oben + infra/Datenfluss-AVV.md Abschnitt 3). Sperre faellt erst, wenn A/B
// "EU >= Baseline" bestaetigt UND Datenfluss EU-resident dokumentiert ist (Gate: security-compliance-guard).
// base_url/deployment sind nicht-geheim und bereits vorbelegt -- Umschalten = nur aiProvider aendern.
param aiProvider = 'anthropic'
param azureAiBaseUrl = 'https://personalink-resource.services.ai.azure.com/api/projects/personalink/openai/v1/'
param azureAiDeployment = 'Mistral-Large-3'
