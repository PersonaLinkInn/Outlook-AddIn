// Log Analytics Workspace + Application Insights (workspace-based).
// Observability ohne Mail-Inhalte: das Backend loggt nur Korrelations-IDs (siehe infra/Datenfluss-AVV.md).
// Daten verbleiben in der gewaehlten EU-Region (Workspace-Region = Deploy-Region).

@description('EU-Region.')
param location string

@description('Ressourcen-Tags.')
param tags object

@description('Name des Log-Analytics-Workspace.')
param logAnalyticsName string

@description('Name der Application-Insights-Ressource.')
param appInsightsName string

@description('Aufbewahrung der Logs in Tagen (Datenminimierung — Default 30).')
@minValue(30)
@maxValue(730)
param retentionInDays int = 30

resource logAnalytics 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: logAnalyticsName
  location: location
  tags: tags
  properties: {
    sku: {
      name: 'PerGB2018'
    }
    retentionInDays: retentionInDays
    features: {
      enableLogAccessUsingOnlyResourcePermissions: true
    }
  }
}

resource appInsights 'Microsoft.Insights/components@2020-02-02' = {
  name: appInsightsName
  location: location
  tags: tags
  kind: 'web'
  properties: {
    Application_Type: 'web'
    WorkspaceResourceId: logAnalytics.id
    // Local-Auth fuer Telemetrie-Ingest belassen (Connection-String). Optional spaeter
    // auf reine Entra-Auth umstellen (DisableLocalAuth: true) + Rolle "Monitoring Metrics Publisher".
    IngestionMode: 'LogAnalytics'
    publicNetworkAccessForIngestion: 'Enabled'
    publicNetworkAccessForQuery: 'Enabled'
  }
}

output appInsightsName string = appInsights.name
output appInsightsConnectionString string = appInsights.properties.ConnectionString
output logAnalyticsId string = logAnalytics.id
