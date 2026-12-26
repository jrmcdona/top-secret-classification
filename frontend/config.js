// Where the back end is. Empty: the pages run on their own and play the demo.
// This is the API in Azure. If you set up another one, infra/app.bicep prints its address.
// Only the address. The passcode never goes in here: the officer types it in the control center.
window.DRAGNET_API ??= location.hostname === "localhost" ? "http://localhost:8080" : "https://dragnet-api.delightfulmoss-e75531a1.eastus2.azurecontainerapps.io";
// Where a copy without a back end, such as a downloaded one, sends people for the live version.
window.DRAGNET_SITE = "https://jrmcdona.github.io/top-secret-classification/ops.html";
