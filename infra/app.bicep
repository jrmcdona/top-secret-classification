// The API and its agents, each in a container of its own, all from one image.
param location string = resourceGroup().location
param image string
param corsOrigins string = ''
@description('true: takes recordings, and runs the transcriber. Needs infra/main.bicep and infra/models.bicep to have been run since they were added.')
param voice bool = false

var suffix = uniqueString(resourceGroup().id)
var agents = concat([ 'classify', 'intake', 'cameras', 'case', 'skeptic', 'liaison', 'contact' ], voice ? [ 'transcriber' ] : [])

resource registry 'Microsoft.ContainerRegistry/registries@2023-07-01' existing = { name: 'dragnet${suffix}' }
resource environment 'Microsoft.App/managedEnvironments@2024-03-01' existing = { name: 'dragnet-env' }
resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = { name: 'dragnet-app' }
resource vault 'Microsoft.KeyVault/vaults@2023-07-01' existing = { name: 'dragnet-${suffix}' }
resource images 'Microsoft.Storage/storageAccounts@2023-05-01' existing = { name: 'dragnet${suffix}' }
resource insights 'Microsoft.Insights/components@2020-02-02' existing = { name: 'dragnet-insights' }
resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' existing = { name: 'dragnet-logs' }
resource cosmos 'Microsoft.DocumentDB/databaseAccounts@2024-11-15' existing = { name: 'dragnet-${suffix}' }

var registries = [ { server: registry.properties.loginServer, identity: identity.id } ]
var size = { cpu: json('0.25'), memory: '0.5Gi' }
var shared = concat([
  { name: 'AZURE_CLIENT_ID', value: identity.properties.clientId } // which identity to sign in with
  { name: 'COSMOS_URL', value: cosmos.properties.documentEndpoint }
  { name: 'APPLICATIONINSIGHTS_CONNECTION_STRING', value: insights.properties.ConnectionString }
], voice ? [ { name: 'RECORDINGS_URL', value: '${images.properties.primaryEndpoints.blob}recordings' } ] : [])

resource api 'Microsoft.App/containerApps@2024-03-01' = {
  name: 'dragnet-api'
  location: location
  identity: { type: 'UserAssigned', userAssignedIdentities: { '${identity.id}': {} } }
  properties: {
    environmentId: environment.id
    configuration: {
      activeRevisionsMode: 'Single'
      ingress: { external: true, targetPort: 8080, transport: 'auto', allowInsecure: false }
      registries: registries
      secrets: [ { name: 'officer-passcode', keyVaultUrl: '${vault.properties.vaultUri}secrets/officer-passcode', identity: identity.id } ]
    }
    template: {
      containers: [
        {
          name: 'api'
          image: image
          resources: size
          env: concat(shared, [
            { name: 'OFFICER_PASSCODE', secretRef: 'officer-passcode' }
            { name: 'CORS_ORIGINS', value: corsOrigins }
            { name: 'LOGS_WORKSPACE', value: logs.properties.customerId } // for the System logs page. Reading them needs the role in infra/main.bicep
            { name: 'IMAGES_URL', value: '${images.properties.primaryEndpoints.blob}subjects' }
          ])
          probes: [
            { type: 'Startup', httpGet: { path: '/healthz', port: 8080 }, periodSeconds: 2, failureThreshold: 30 }
            { type: 'Liveness', httpGet: { path: '/healthz', port: 8080 }, periodSeconds: 15 }
            { type: 'Readiness', httpGet: { path: '/readyz', port: 8080 }, periodSeconds: 10, timeoutSeconds: 12 }
          ]
        }
      ]
      // One copy is always awake, or the first visitor waits half a minute. About 6 to 20 dollars a month
      scale: { minReplicas: 1, maxReplicas: 3, rules: [ { name: 'http', http: { metadata: { concurrentRequests: '80' } } } ] }
    }
  }
}

// These always start, so run infra/demo.sh off after a deployment. No address: nobody can call an agent. It finds its work in Cosmos DB, and wakes the next one by saving its answer there.
resource workers 'Microsoft.App/containerApps@2024-03-01' = [for name in agents: {
  name: 'dragnet-${name}'
  location: location
  identity: { type: 'UserAssigned', userAssignedIdentities: { '${identity.id}': {} } }
  properties: {
    environmentId: environment.id
    configuration: { activeRevisionsMode: 'Single', registries: registries }
    template: {
      containers: [
        {
          name: name
          image: image
          command: [ 'python', '-m', 'dragnet', name ]
          resources: size
          env: concat(shared, [
            { name: 'AI_ENDPOINT', value: 'https://dragnet-ai-${suffix}.services.ai.azure.com' }
            { name: 'IMAGES_URL', value: '${images.properties.primaryEndpoints.blob}subjects' } // Face Match compares these
          ])
        }
      ]
      scale: { minReplicas: 1, maxReplicas: 1 } // infra/demo.sh stops it. With a minimum of 0, nothing would ever wake it
    }
  }
}]

output url string = 'https://${api.properties.configuration.ingress.fqdn}'
