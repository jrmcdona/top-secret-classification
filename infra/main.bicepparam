using 'main.bicep'
// setup.sh passes these through the environment, so the passcode is never on a command line or in a file.
param location = readEnvironmentVariable('LOCATION', 'eastus2')
param githubSubject = readEnvironmentVariable('GITHUB_SUBJECT', '')
param officerPasscode = readEnvironmentVariable('OFFICER_PASSCODE', '')
param testerObjectId = readEnvironmentVariable('TESTER_OBJECT_ID', '')
