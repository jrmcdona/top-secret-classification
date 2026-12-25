using 'main.bicep'
// setup.sh passes these through the environment, so the connection string is never on a command line or in a file.
param location = readEnvironmentVariable('LOCATION')
param githubSubject = readEnvironmentVariable('GITHUB_SUBJECT')
param databaseUrl = readEnvironmentVariable('DATABASE_URL', '')
