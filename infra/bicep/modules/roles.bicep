// Rollen-Zuweisungen (RBAC) fuer die System-Managed-Identity der Function App.
// - Key Vault Secrets User  -> Backend darf LLM-Key LESEN (nicht schreiben).
// - Storage Blob Data Owner -> Function-Runtime (AzureWebJobsStorage) + Deployment-Package (keyless).
// Optional: Key Vault Secrets Officer fuer einen Admin/Gruppe (Secret setzen/rotieren).

@description('Name des Key Vault.')
param keyVaultName string

@description('Name des Storage Accounts.')
param storageAccountName string

@description('Principal-ID der Function-Managed-Identity.')
param functionPrincipalId string

@description('Optional: Object-ID eines Admins/einer Gruppe fuer "Key Vault Secrets Officer". Leer = ueberspringen.')
param secretsAdminObjectId string = ''

// Built-in Role Definition IDs (stabil, ueber alle Tenants gleich)
var keyVaultSecretsUserRoleId = '4633458b-17de-408a-b874-0445c86b69e6'
var keyVaultSecretsOfficerRoleId = 'b86a8fe4-44ce-4948-aee5-eccb2c155cd7'
var storageBlobDataOwnerRoleId = 'b7e6dc6d-f1e8-4753-8033-0f276bb0955b'

resource keyVault 'Microsoft.KeyVault/vaults@2023-07-01' existing = {
  name: keyVaultName
}

resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' existing = {
  name: storageAccountName
}

// Function-Identity darf Secrets im Key Vault lesen
resource kvSecretsUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(keyVault.id, functionPrincipalId, keyVaultSecretsUserRoleId)
  scope: keyVault
  properties: {
    principalId: functionPrincipalId
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', keyVaultSecretsUserRoleId)
    principalType: 'ServicePrincipal'
  }
}

// Function-Identity darf Storage-Blobs lesen/schreiben (Runtime + Deployment, keyless)
resource storageBlobOwner 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage.id, functionPrincipalId, storageBlobDataOwnerRoleId)
  scope: storage
  properties: {
    principalId: functionPrincipalId
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataOwnerRoleId)
    principalType: 'ServicePrincipal'
  }
}

// Optional: Admin/Gruppe darf Secrets setzen/rotieren
resource adminSecretsOfficer 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (!empty(secretsAdminObjectId)) {
  name: guid(keyVault.id, secretsAdminObjectId, keyVaultSecretsOfficerRoleId)
  scope: keyVault
  properties: {
    principalId: secretsAdminObjectId
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', keyVaultSecretsOfficerRoleId)
  }
}
