// The models Dragnet is testing. Each is paid for by the token, so an idle one costs nothing.
//   az deployment group create --resource-group dragnet --name dragnet-models --template-file infra/models.bicep
// infra/setup.sh finds this resource afterwards and gives the app access to it.
param location string = resourceGroup().location
@description('Object ID of a person who may call the models while testing. Empty gives no one access.')
param testerObjectId string = ''

// Capacity is a speed limit, in thousands of tokens a minute for most models. It is low on purpose, because it also limits spending.
// Prices are US dollars for a million tokens, in and out, in December 2026.
var models = [
  { name: 'fast-luna', format: 'OpenAI', model: 'gpt-6-luna', version: '2026-09-22', capacity: 100 }          // 0.10, 0.50
  { name: 'fast-oss', format: 'OpenAI-OSS', model: 'gpt-oss-120b', version: '4', capacity: 100 }              // 0.15, 0.60
  { name: 'reason-sol', format: 'OpenAI', model: 'gpt-6.1-sol', version: '2026-09-29', capacity: 50 }         // 2, 10
  { name: 'reason-grok', format: 'xAI', model: 'grok-4.7', version: '1', capacity: 50 }                       // 2, 6
  { name: 'embed-small', format: 'OpenAI', model: 'text-embedding-3-small', version: '1', capacity: 100 }     // 0.02
  { name: 'speech', format: 'OpenAI', model: 'gpt-4o-transcribe-diarize', version: '2025-10-15', capacity: 50 } // about 0.006 a minute of sound. Says who spoke. Azure ends it on 15 April 2027
]

var suffix = uniqueString(resourceGroup().id)
var cognitiveServicesUser = 'a97b65f3-24c7-4388-baec-2e87135dc908'

// No keys. People and the app sign in with their own identity.
resource ai 'Microsoft.CognitiveServices/accounts@2025-06-01' = {
  name: 'dragnet-ai-${suffix}'
  location: location
  kind: 'AIServices'
  sku: { name: 'S0' }
  identity: { type: 'SystemAssigned' }
  properties: {
    customSubDomainName: 'dragnet-ai-${suffix}'
    disableLocalAuth: true
    publicNetworkAccess: 'Enabled'
  }
}

// One at a time, because the resource refuses changes while another is in progress.
@batchSize(1)
resource deployments 'Microsoft.CognitiveServices/accounts/deployments@2025-06-01' = [for m in models: {
  parent: ai
  name: m.name
  sku: { name: 'GlobalStandard', capacity: m.capacity }
  properties: {
    model: { format: m.format, name: m.model, version: m.version }
    versionUpgradeOption: 'NoAutoUpgrade'
  }
}]

resource testerCallsModels 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (!empty(testerObjectId)) {
  name: guid(ai.id, testerObjectId, cognitiveServicesUser)
  scope: ai
  properties: {
    principalId: testerObjectId
    principalType: 'User'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', cognitiveServicesUser)
  }
}

output name string = ai.name
output endpoint string = ai.properties.endpoint
output deployments array = [for m in models: m.name]
