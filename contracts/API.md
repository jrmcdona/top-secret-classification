# API between the front end and the back end

A first version. Change it here before changing either side.

| Call | Does | Answers |
|---|---|---|
| `POST /api/items` | Takes a tip, email, document, or recording. Stores it, then returns. Calls no model | `202` with `{ "id": "itm_…" }` |
| `GET /api/items/{id}` | One item: its mark, route, and status | The [envelope](envelope.schema.json) |
| `GET /api/cases` and `/api/cases/{id}` | The twenty, and one case with its timeline | Fields as in `frontend/people.js` |
| `GET /api/events` | Live messages for the operations room, as server-sent events | Hops, below |
| `GET /api/releases` | What is waiting for a release officer | Decisions with the exact text to be sent |
| `POST /api/releases/{id}` | `{ "approve": true }`. Needs a signed-in person | `204`, or `409` if already decided |

## A hop

One message crossing the network. The operations room already plays these, from `frontend/rules/engine.js`.

```json
{ "id": "hop_01H…", "at": "2026-12-22T03:14:09Z", "itemId": "itm_01H…", "caseId": "DN-401",
  "from": "exchange", "to": "border", "kind": "tearline", "says": "Border: tear line only" }
```

- `from` and `to`: `inbox docs calls tips stations classify vault router sentinel officer fbi exchange cia marshals border fusion state local host interpol ally`
- `kind`: `arrive store mark read alert ask ok approve full tearline hold deny act result attack`
- `says` never contains secret text. The operations room is not cleared for everything.

## Proposed: the model reads a signal

Not built yet. The control center already does this with Claude when it runs on claude.ai, in `frontend/room/reader.js`. This route would let it use a Foundry model everywhere else.

`POST /api/read` with `{ "text": "…", "from": "tips" }` answers with the fields that `read()` in `reader.js` returns: `person level levelWhy danger dangerWhy planted source city country at abroad foreign needs tearline act unsure`. It answers `503` when the model is down, and the page then goes on with the rules alone. It needs a limit for each caller, because each call costs money.

## Added for cases abroad

- New recipients: `host`, `interpol`, `ally`. New fields on a lead: `abroad`, `releasable`.
- New golden answers: `golden/sharing-world.jsonl`. The older files are unchanged, so earlier ports of the rules still match them.

## Proposed: voice

The website and the control center can both record a voice. Today the words are made in the browser and nothing leaves it. The back end needs:

- `POST /api/items` with `multipart/form-data`: `item` (the JSON it takes today, plus `seconds`) and `audio` (webm, mp4 or wav, 60 seconds and 5 MB at most). Returns `202 { id }`.
- Keep the audio in Azure Blob Storage and its address in the Cosmos DB record. Give it out only through a short-lived link, and only to someone cleared for the item.
- Make the transcript again on the server. The browser's words are a draft. Keep both, and send a `hop` when the transcript is ready.
- Text in a transcript is evidence, like any other text. It never gives orders.

## Proposed: what the model returns about a person

`POST /api/read` adds `subject`, or null:
`{ role: "suspect"|"victim"|"witness"|"none", look: { sex, build, height, skin, hair, style, beard, eyes, age }, marks, clothes, vehicle, why, same_as }`

The allowed values are `LOOK` in `frontend/rules/subject.js`. Anything not said is null. Code then decides (`decideSubject`): only a described adult suspect, with a reason and two lasting details, opens a new subject. A repeat joins an earlier subject only when code finds two details that agree and none that rule it out. `evals/subjects.mjs` holds the checks to copy.

## Proposed: new people, and who has been arrested

Not built yet. A new signal can describe someone who isn't one of the twenty. That person joins the board, gets a face, and stays there after a restart.

| Call | Does | Answers |
|---|---|---|
| `GET /api/cases` | The twenty, then everyone added since. The site asks here first, and uses `frontend/people.js` only when the back end is down | As now, with `state` and `images` added |
| `POST /api/subjects` | Opens a case from a signal: `{ "itemId": "itm_…", "look": { … } }`. Needs a signed-in person | `201` with the new case. `images.status` is `drawing` |
| `POST /api/arrests` | `{ "caseId": "DN-541" }`. Needs a signed-in person. No agent may call it | `201`, or `409` if already in custody |
| `DELETE /api/arrests` | Sets everyone loose, for the next demo. Needs a signed-in person | `204` |

```json
{ "look": { "sex": "f", "age": 40, "build": "thin", "skin": "olive", "hair": "red", "style": "long", "beard": null, "eyes": "Green" },
  "state": "at large",
  "images": { "status": "ready", "face": "https://…/21/face.jpg", "arrest": "https://…/21/arrest.jpg" } }
```

**Rules**
- **A new person is only ever called "Subject 21", 22, and so on.** A name from the signal is kept in the item and never shown, spoken, or put in a broadcast. Otherwise anyone could type a real person's name and get a convincing video of their arrest.
- **No photo may be uploaded or copied.** Faces come only from the options in `look`.
- What the signal doesn't say is left `null`, and the drawing job picks something. The page marks those as unknown.
- `sex`, `skin` and the rest describe an invented character for drawing. They are never used to decide who is dangerous, who matches, or who is told.

**Where it is kept**

| What | Where |
|---|---|
| People and their `look` | Cosmos DB, container `cases`, partition key `/caseId`. The same place as the twenty, with `"kind": "subject"` |
| Arrests: who, when, by whom | Cosmos DB, container `decisions`, partition key `/caseId`. Only ever added to, so setting everyone loose adds a record too |
| Images | Azure Blob Storage, at `subjects/<number>/`. The record holds only the path |

**Drawing a face** runs as a separate job, never inside the API. `tools/faces/` makes the portrait in about a minute and the arrest shot in about two, on two CPU cores. Until then the page shows a silhouette. If it fails, the silhouette stays, and the case works without a face. Limit it to a few a day, because each one uses paid compute.

