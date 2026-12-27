// What Dragnet needs in Azure before the first deployment. infra/setup.sh runs this once. It is safe to run again.
param location string = resourceGroup().location
@description('Who GitHub says it is when it signs in from the main branch. Empty leaves GitHub out.')
param githubSubject string = ''
@secure()
@description('What the release officer signs in with. Empty keeps the one that is already stored.')
param officerPasscode string = ''
@description('Object ID of a person who may read and write the data while testing. Empty gives no one access.')
param testerObjectId string = ''

var suffix = uniqueString(resourceGroup().id)
var roles = {
  acrPull: '7f951dda-4ed3-4680-a7ca-43fe172d538d'
  acrPush: '8311e382-0749-4cb8-b61a-304f252e45ec'
  contributor: 'b24988ac-6180-42a0-ab88-20f7382dd24c'
  secretsUser: '4633458b-17de-408a-b874-0445c86b69e6'
  blobContributor: 'ba92f5b4-2d11-453d-a403-e96b0029c9fe'
  logsReader: '73c42c96-874c-492b-b04d-ab87d138a893' // Log Analytics Reader
  cognitiveServicesUser: 'a97b65f3-24c7-4388-baec-2e87135dc908'
}

resource registry 'Microsoft.ContainerRegistry/registries@2023-07-01' = {
  name: 'dragnet${suffix}'
  location: location
  sku: { name: 'Basic' }
  properties: { adminUserEnabled: false }
}

resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: 'dragnet-logs'
  location: location
  properties: { sku: { name: 'PerGB2018' }, retentionInDays: 30, workspaceCapping: { dailyQuotaGb: 1 } }
}

// Traces from the API and the agents. They are kept in the same workspace, under the same daily limit.
resource insights 'Microsoft.Insights/components@2020-02-02' = {
  name: 'dragnet-insights'
  location: location
  kind: 'web'
  properties: { Application_Type: 'web', WorkspaceResourceId: logs.id }
}

resource environment 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: 'dragnet-env'
  location: location
  properties: {
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: { customerId: logs.properties.customerId, sharedKey: logs.listKeys().primarySharedKey }
    }
  }
}

resource vault 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: 'dragnet-${suffix}'
  location: location
  properties: { tenantId: tenant().tenantId, sku: { family: 'A', name: 'standard' }, enableRbacAuthorization: true }
}

resource passcodeSecret 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = if (!empty(officerPasscode)) {
  parent: vault
  name: 'officer-passcode'
  properties: { value: officerPasscode }
}

// The free tier: 1,000 request units a second and 25 GB. The limit below stops it from ever using more. One such account per subscription.
resource cosmos 'Microsoft.DocumentDB/databaseAccounts@2024-11-15' = {
  name: 'dragnet-${suffix}'
  location: location
  kind: 'GlobalDocumentDB'
  properties: {
    databaseAccountOfferType: 'Standard'
    enableFreeTier: true
    capacity: { totalThroughputLimit: 1000 }
    locations: [ { locationName: location, failoverPriority: 0, isZoneRedundant: false } ]
    consistencyPolicy: { defaultConsistencyLevel: 'Session' }
    disableLocalAuth: true
    minimalTlsVersion: 'Tls12'
    backupPolicy: { type: 'Periodic', periodicModeProperties: { backupIntervalInMinutes: 1440, backupRetentionIntervalInHours: 48, backupStorageRedundancy: 'Local' } }
  }
}

resource database 'Microsoft.DocumentDB/databaseAccounts/sqlDatabases@2024-11-15' = {
  parent: cosmos
  name: 'dragnet'
  properties: { resource: { id: 'dragnet' }, options: { throughput: 1000 } }
}

// The same three as in backend/dragnet/db.py. Items and hops are forgotten after 90 days. Releases and decisions are kept.
var containers = [
  { name: 'items', key: '/id', ttl: 7776000 }
  { name: 'hops', key: '/stream', ttl: 7776000 }
  { name: 'releases', key: '/itemId', ttl: -1 }
]
resource boxes 'Microsoft.DocumentDB/databaseAccounts/sqlDatabases/containers@2024-11-15' = [for c in containers: {
  parent: database
  name: c.name
  properties: { resource: { id: c.name, partitionKey: { paths: [ c.key ], kind: 'Hash' }, defaultTtl: c.ttl } }
}]

// Read and write the documents, but not the account. This is Cosmos DB's own kind of role, not an Azure one.
var dataContributor = '${cosmos.id}/sqlRoleDefinitions/00000000-0000-0000-0000-000000000002'
resource appUsesData 'Microsoft.DocumentDB/databaseAccounts/sqlRoleAssignments@2024-11-15' = {
  parent: cosmos
  name: guid(cosmos.id, appIdentity.id, dataContributor)
  properties: { principalId: appIdentity.properties.principalId, roleDefinitionId: dataContributor, scope: cosmos.id }
}
resource testerUsesData 'Microsoft.DocumentDB/databaseAccounts/sqlRoleAssignments@2024-11-15' = if (!empty(testerObjectId)) {
  parent: cosmos
  name: guid(cosmos.id, testerObjectId, dataContributor)
  properties: { principalId: testerObjectId, roleDefinitionId: dataContributor, scope: cosmos.id }
}

// Drawn faces of invented people. Anyone may look at them, as on any website. Only the person testing can add one, until the drawing job exists.
resource images 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: 'dragnet${suffix}'
  location: location
  kind: 'StorageV2'
  sku: { name: 'Standard_LRS' }
  properties: { allowBlobPublicAccess: true, allowSharedKeyAccess: false, minimumTlsVersion: 'TLS1_2', supportsHttpsTrafficOnly: true }
}
resource blobs 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = { parent: images, name: 'default' }
resource subjects 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobs
  name: 'subjects'
  properties: { publicAccess: 'Blob' } // each image by its address, but no list of them
}

// Recordings from the tip line. Private: only the API and the transcriber can open one. Forgotten after 90 days, like the items.
resource recordings 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobs
  name: 'recordings'
  properties: { publicAccess: 'None' }
}
resource appUsesRecordings 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(recordings.id, appIdentity.id, roles.blobContributor)
  scope: recordings
  properties: {
    principalId: appIdentity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.blobContributor)
  }
}
resource forgetRecordings 'Microsoft.Storage/storageAccounts/managementPolicies@2023-05-01' = {
  parent: images
  name: 'default'
  properties: {
    policy: {
      rules: [
        {
          name: 'forget-recordings'
          type: 'Lifecycle'
          definition: {
            filters: { blobTypes: [ 'blockBlob' ], prefixMatch: [ 'recordings/' ] }
            actions: { baseBlob: { delete: { daysAfterCreationGreaterThan: 90 } } }
          }
        }
      ]
    }
  }
}
resource testerAddsImages 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (!empty(testerObjectId)) {
  name: guid(images.id, testerObjectId, roles.blobContributor)
  scope: images
  properties: { principalId: testerObjectId, roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.blobContributor) }
}

// infra/models.bicep makes this one, and has to run first.
resource ai 'Microsoft.CognitiveServices/accounts@2025-06-01' existing = { name: 'dragnet-ai-${suffix}' }
resource appCallsModels 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(ai.id, appIdentity.id, roles.cognitiveServicesUser)
  scope: ai
  properties: {
    principalId: appIdentity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.cognitiveServicesUser)
  }
}

// The identity of the API and the agents. It reads one vault, pulls images, uses the data, and calls the models. It has no password.
resource appIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: 'dragnet-app'
  location: location
}

resource appPulls 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(registry.id, appIdentity.id, roles.acrPull)
  scope: registry
  properties: {
    principalId: appIdentity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.acrPull)
  }
}

// For the System logs page. The API asks the workspace, and takes addresses and keys out before anyone sees a line.
resource appReadsLogs 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(logs.id, appIdentity.id, roles.logsReader)
  scope: logs
  properties: {
    principalId: appIdentity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.logsReader)
  }
}

resource appReadsSecrets 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(vault.id, appIdentity.id, roles.secretsUser)
  scope: vault
  properties: {
    principalId: appIdentity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.secretsUser)
  }
}

// GitHub's identity. Only the main branch of this one repository can use it, and only inside this resource group.
resource githubIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = if (!empty(githubSubject)) {
  name: 'dragnet-github'
  location: location
}

resource githubTrust 'Microsoft.ManagedIdentity/userAssignedIdentities/federatedIdentityCredentials@2023-01-31' = if (!empty(githubSubject)) {
  parent: githubIdentity
  name: 'main-branch'
  properties: {
    issuer: 'https://token.actions.githubusercontent.com'
    subject: githubSubject
    audiences: [ 'api://AzureADTokenExchange' ]
  }
}

resource githubDeploys 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (!empty(githubSubject)) {
  name: guid(resourceGroup().id, githubIdentity.id, roles.contributor)
  properties: {
    principalId: githubIdentity!.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.contributor)
  }
}

resource githubPushes 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (!empty(githubSubject)) {
  name: guid(registry.id, githubIdentity.id, roles.acrPush)
  scope: registry
  properties: {
    principalId: githubIdentity!.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.acrPush)
  }
}

output githubClientId string = empty(githubSubject) ? '' : githubIdentity!.properties.clientId
output registry string = registry.name
output cosmosUrl string = cosmos.properties.documentEndpoint
