// Azure Key Vault — RBAC-Autorisierung (KEINE Access Policies), Soft-Delete + Purge-Protection.
// Es werden hier KEINE Secrets angelegt. Der LLM-Key wird out-of-band gesetzt
// (infra/scripts/set-keyvault-secret.ps1) und zur Laufzeit per Managed Identity gezogen.

@description('EU-Region.')
param location string

@description('Ressourcen-Tags.')
param tags object

@description('Name des Key Vault (global eindeutig, <=24 Zeichen).')
param keyVaultName string

@description('Entra-Tenant des Vaults.')
param tenantId string

resource keyVault 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: keyVaultName
  location: location
  tags: tags
  properties: {
    tenantId: tenantId
    sku: {
      family: 'A'
      name: 'standard'
    }
    // RBAC statt Access Policies -> Zugriff ausschliesslich ueber Rollen (siehe roles.bicep).
    enableRbacAuthorization: true
    enableSoftDelete: true
    softDeleteRetentionInDays: 90
    enablePurgeProtection: true
    publicNetworkAccess: 'Enabled'
    networkAcls: {
      defaultAction: 'Allow'
      bypass: 'AzureServices'
    }
  }
}

output keyVaultName string = keyVault.name
output keyVaultUri string = keyVault.properties.vaultUri
output keyVaultId string = keyVault.id
