// Where the back end is. Empty: the pages run on their own and play the story.
// When you deploy, put the API's address here, such as "https://dragnet-api.example.azurecontainerapps.io".
// Only the address. The passcode never goes in here: the officer types it in the control center.
window.DRAGNET_API ??= location.hostname === "localhost" ? "http://localhost:8080" : "";
