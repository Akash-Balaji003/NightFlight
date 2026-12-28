// Everything NightFlight needs in Azure. Running it again only changes what is different.

param location string = resourceGroup().location

@description('Where the two images are, without the tag')
param webImage string
param dailyImage string
param tag string = 'latest'

@description('Which GitHub repository and branch may deploy')
param githubSubject string

var storageName = 'nightflight${uniqueString(resourceGroup().id)}'
var contributor = subscriptionResourceId(
  'Microsoft.Authorization/roleDefinitions', 'b24988ac-6180-42a0-ab88-20f7382dd24c')

// ---------- the shared folder ----------
resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: storageName
  location: location
  sku: { name: 'Standard_LRS' }
  kind: 'StorageV2'
  properties: {
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
    allowBlobPublicAccess: false
  }

  resource files 'fileServices' = {
    name: 'default'
    resource live 'shares' = {
      name: 'live'
      properties: { shareQuota: 1 } // GB
    }
  }
}

// ---------- the place where the containers run, and their logs ----------
resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: 'nightflight-logs'
  location: location
  properties: {
    sku: { name: 'PerGB2018' }
    retentionInDays: 30
    workspaceCapping: { dailyQuotaGb: json('0.1') } // logs can never become expensive
  }
}

resource environment 'Microsoft.App/managedEnvironments@2026-07-01' = {
  name: 'nightflight-env'
  location: location
  properties: {
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: {
        customerId: logs.properties.customerId
        sharedKey: logs.listKeys().primarySharedKey
      }
    }
    environmentMode: 'WorkloadProfiles'
    workloadProfiles: [{ name: 'Consumption', workloadProfileType: 'Consumption' }]
  }

  // the same folder twice: the site may only read, only the daily job may write
  resource readOnly 'storages' = {
    name: 'live-read'
    properties: {
      azureFile: {
        accountName: storage.name
        accountKey: storage.listKeys().keys[0].value
        shareName: storage::files::live.name
        accessMode: 'ReadOnly'
      }
    }
  }
  resource readWrite 'storages' = {
    name: 'live-write'
    properties: {
      azureFile: {
        accountName: storage.name
        accountKey: storage.listKeys().keys[0].value
        shareName: storage::files::live.name
        accessMode: 'ReadWrite'
      }
    }
  }
}

// ---------- 1. the website ----------
resource web 'Microsoft.App/containerApps@2025-01-01' = {
  name: 'nightflight'
  location: location
  properties: {
    environmentId: environment.id
    workloadProfileName: 'Consumption'
    configuration: {
      activeRevisionsMode: 'Single'
      ingress: { external: true, targetPort: 8000, allowInsecure: false }
    }
    template: {
      containers: [
        {
          name: 'web'
          image: '${webImage}:${tag}'
          resources: { cpu: json('0.25'), memory: '0.5Gi' }
          volumeMounts: [{ volumeName: 'live', mountPath: '/app/data/live' }]
          probes: [
            {
              type: 'Startup'
              httpGet: { path: '/api/health', port: 8000 }
              periodSeconds: 2
              failureThreshold: 30
            }
            {
              type: 'Liveness'
              httpGet: { path: '/api/health', port: 8000 }
              periodSeconds: 30
            }
          ]
        }
      ]
      // asleep without visitors, and never more than 2 copies: that keeps the costs limited
      scale: {
        minReplicas: 0
        maxReplicas: 2
        rules: [{ name: 'visitors', http: { metadata: { concurrentRequests: '50' } } }]
      }
      volumes: [
        {
          name: 'live'
          storageType: 'AzureFile'
          storageName: environment::readOnly.name
          mountOptions: 'uid=1000,gid=1000'
        }
      ]
    }
  }
}

// ---------- 2. the daily job ----------
resource daily 'Microsoft.App/jobs@2025-01-01' = {
  name: 'nightflight-daily'
  location: location
  properties: {
    environmentId: environment.id
    workloadProfileName: 'Consumption'
    configuration: {
      triggerType: 'Schedule'
      scheduleTriggerConfig: { cronExpression: '30 6 * * *' } // every day at 06:30 UTC
      replicaTimeout: 1800 // stop it after half an hour
      replicaRetryLimit: 2 // try again if a download fails
    }
    template: {
      containers: [
        {
          name: 'daily'
          image: '${dailyImage}:${tag}'
          resources: { cpu: json('1'), memory: '2Gi' }
          volumeMounts: [{ volumeName: 'live', mountPath: '/app/data/live' }]
        }
      ]
      volumes: [
        {
          name: 'live'
          storageType: 'AzureFile'
          storageName: environment::readWrite.name
          mountOptions: 'uid=1000,gid=1000'
        }
      ]
    }
  }
}

// ---------- GitHub may deploy, without a password ----------
resource github 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: 'nightflight-github'
  location: location

  resource main 'federatedIdentityCredentials' = {
    name: 'main-branch'
    properties: {
      issuer: 'https://token.actions.githubusercontent.com'
      subject: githubSubject
      audiences: ['api://AzureADTokenExchange']
    }
  }
}

// only inside this resource group, not in the rest of the subscription
resource githubMayDeploy 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(resourceGroup().id, github.id, contributor)
  properties: {
    roleDefinitionId: contributor
    principalId: github.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

output url string = 'https://${web.properties.configuration.ingress.fqdn}'
output storageName string = storage.name
output githubClientId string = github.properties.clientId
