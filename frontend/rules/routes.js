// Endpoints and limits for the router.
export default {
  "endpoints": {
    "human-now":  { "kind": "person",   "fallback": "human-now", "timeoutSeconds": 60 },
    "quarantine": { "kind": "person",   "fallback": "human-now", "timeoutSeconds": 3600 },
    "rules":      { "kind": "code",     "fallback": "fast",      "timeoutSeconds": 1 },
    "form":       { "kind": "reader",   "service": "document-intelligence",        "fallback": "document", "timeoutSeconds": 60 },
    "document":   { "kind": "reader",   "service": "content-understanding",        "fallback": "person",   "timeoutSeconds": 120 },
    "speech":     { "kind": "reader",   "service": "content-understanding-audio",  "fallback": "person",   "timeoutSeconds": 180 },
    "fast":       { "kind": "model",    "deployment": "env:FAST_DEPLOYMENT",       "fallback": "reason",   "timeoutSeconds": 20,  "minConfidence": 0.75 },
    "reason":     { "kind": "model",    "deployment": "env:REASON_DEPLOYMENT",     "fallback": "person",   "timeoutSeconds": 120, "minConfidence": 0.75 }
  },
  "limits": { "longTextWords": 350, "shortTextWords": 3, "manyMessages": 8 },
  "knownForms": ["booking-sheet", "warrant", "vehicle-registration", "motel-register"]
};
