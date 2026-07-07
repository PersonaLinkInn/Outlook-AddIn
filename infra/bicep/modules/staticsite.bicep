// =====================================================================================
// WS-A · Static-Website-Hosting fuer das Add-in-Frontend (azure-platform)
// Dediziertes StorageV2-Konto in der EU-Region (GWC). Liefert die statischen Add-in-Dateien
// (addin/dist: taskpane.html, JS, Icons) ueber den $web-Static-Website-Endpoint.
//
// WICHTIG: Frontend = NUR statische HTML/JS/Icons, KEINE Mail-Inhalte/PII. Die Datenresidenz-
// Pflicht fuer Inhalte betrifft das Backend (Function App, GWC), nicht dieses Frontend-Konto.
//
// Keyless: allowSharedKeyAccess=false -> Upload nur per Entra (Storage Blob Data Contributor).
// Die Static-Website-AKTIVIERUNG ($web, index/404) ist Data-Plane und steht NICHT im Bicep,
// sondern als Runbook-Schritt (`az storage blob service-properties update --static-website ...`).
// =====================================================================================

@description('EU-Region.')
param location string

@description('Ressourcen-Tags.')
param tags object

@description('Name des Static-Website-Storage-Kontos (global eindeutig, 3-24, nur Kleinbuchstaben/Ziffern).')
@minLength(3)
@maxLength(24)
param staticSiteName string

@description('Optional: Object-ID des Deployers (User/Gruppe/Service-Principal), der per "Storage Blob Data Contributor" keyless ins $web hochlaedt. Leer = ueberspringen (dann Rolle manuell im Runbook setzen).')
param deployerObjectId string = ''

// Built-in Role Definition ID: Storage Blob Data Contributor (stabil ueber alle Tenants).
var storageBlobDataContributorRoleId = 'ba92f5b4-2d11-453d-a403-e96b0029c9fe'

resource staticSite 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: staticSiteName
  location: location
  tags: tags
  sku: {
    name: 'Standard_LRS'
  }
  kind: 'StorageV2'
  properties: {
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
    // Keyless: kein Shared-Key -> Upload nur per Managed Identity / Entra (--auth-mode login).
    allowSharedKeyAccess: false
    // Kein anonymer Blob-Public-Access. Der $web-Static-Website-Endpoint liefert anonym ueber ein
    // SEPARATES Feature (nach Aktivierung) und ist davon unabhaengig -> beides bleibt aus.
    allowBlobPublicAccess: false
    publicNetworkAccess: 'Enabled'
    networkAcls: {
      defaultAction: 'Allow'
      bypass: 'AzureServices'
    }
  }
}

// Deployer darf $web keyless befuellen: az storage blob upload-batch -d '$web' --auth-mode login.
resource deployerBlobContributor 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (!empty(deployerObjectId)) {
  name: guid(staticSite.id, deployerObjectId, storageBlobDataContributorRoleId)
  scope: staticSite
  properties: {
    principalId: deployerObjectId
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataContributorRoleId)
  }
}

@description('Name des Static-Website-Storage-Kontos.')
output staticSiteName string = staticSite.name

@description('Resource-ID des Static-Website-Storage-Kontos.')
output staticSiteId string = staticSite.id

// Hinweis: primaryEndpoints.web ist fuer StorageV2 deterministisch (https://<konto>.z<N>.web.core.windows.net/),
// liefert aber erst NACH der Static-Website-Aktivierung (Data-Plane, Runbook) tatsaechlich Inhalte.
// Daraus wird im Runbook ADDIN_HOST (Host ohne Schema/Slash) gebildet.
@description('Web-Endpoint des Static-Website-Kontos (Basis fuer ADDIN_HOST; Inhalte erst nach Aktivierung).')
output staticSiteWebEndpoint string = staticSite.properties.primaryEndpoints.web
