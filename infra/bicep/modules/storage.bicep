// Storage Account fuer die Function App (Flex Consumption).
// Keyless: Shared-Key-Zugriff deaktiviert -> Function-Identity verbindet sich per Entra (AzureWebJobsStorage__accountName).
// Enthaelt den Deployment-Container fuer das Function-Package (identity-based deployment).

@description('EU-Region.')
param location string

@description('Ressourcen-Tags.')
param tags object

@description('Name des Storage Accounts (global eindeutig, 3-24, nur Kleinbuchstaben/Ziffern).')
param storageName string

@description('Name des Blob-Containers fuer das Deployment-Package.')
param deployContainerName string

resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: storageName
  location: location
  tags: tags
  sku: {
    name: 'Standard_LRS'
  }
  kind: 'StorageV2'
  properties: {
    minimumTlsVersion: 'TLS1_2'
    allowBlobPublicAccess: false
    // Keyless: kein Shared-Key -> Zugriff nur per Managed Identity / Entra.
    allowSharedKeyAccess: false
    supportsHttpsTrafficOnly: true
    publicNetworkAccess: 'Enabled'
    networkAcls: {
      defaultAction: 'Allow'
      bypass: 'AzureServices'
    }
  }
}

resource blobService 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = {
  parent: storage
  name: 'default'
}

resource deployContainer 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobService
  name: deployContainerName
  properties: {
    publicAccess: 'None'
  }
}

output storageName string = storage.name
output storageId string = storage.id
output primaryBlobEndpoint string = storage.properties.primaryEndpoints.blob
