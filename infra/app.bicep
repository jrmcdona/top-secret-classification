// The running app. GitHub deploys this on every push to main, after the tests.
param location string = resourceGroup().location
param image string
param supabaseUrl string = ''
param corsOrigins string = ''

var suffix = uniqueString(resourceGroup().id)

resource registry 'Microsoft.ContainerRegistry/registries@2023-07-01' existing = { name: 'dragnet${suffix}' }
resource environment 'Microsoft.App/managedEnvironments@2024-03-01' existing = { name: 'dragnet-env' }
resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = { name: 'dragnet-app' }
resource vault 'Microsoft.KeyVault/vaults@2023-07-01' existing = { name: 'dragnet-${suffix}' }

resource app 'Microsoft.App/containerApps@2024-03-01' = {
  name: 'dragnet-api'
  location: location
  identity: { type: 'UserAssigned', userAssignedIdentities: { '${identity.id}': {} } }
  properties: {
    environmentId: environment.id
    configuration: {
      activeRevisionsMode: 'Single'
      ingress: { external: true, targetPort: 8080, transport: 'auto', allowInsecure: false }
      registries: [ { server: registry.properties.loginServer, identity: identity.id } ]
      secrets: [ { name: 'database-url', keyVaultUrl: '${vault.properties.vaultUri}secrets/database-url', identity: identity.id } ]
    }
    template: {
      containers: [
        {
          name: 'api'
          image: image
          resources: { cpu: json('0.25'), memory: '0.5Gi' }
          env: [
            { name: 'DATABASE_URL', secretRef: 'database-url' }
            { name: 'SUPABASE_URL', value: supabaseUrl }
            { name: 'CORS_ORIGINS', value: corsOrigins }
          ]
          probes: [
            { type: 'Startup', httpGet: { path: '/healthz', port: 8080 }, periodSeconds: 2, failureThreshold: 30 }
            { type: 'Liveness', httpGet: { path: '/healthz', port: 8080 }, periodSeconds: 15 }
            { type: 'Readiness', httpGet: { path: '/readyz', port: 8080 }, periodSeconds: 10, timeoutSeconds: 12 }
          ]
        }
      ]
      // One copy always runs, because it also works through the queue.
      scale: { minReplicas: 1, maxReplicas: 3, rules: [ { name: 'http', http: { metadata: { concurrentRequests: '80' } } } ] }
    }
  }
}

output url string = 'https://${app.properties.configuration.ingress.fqdn}'
