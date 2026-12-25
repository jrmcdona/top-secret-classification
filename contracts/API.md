# API between the front end and the back end

A first version. Change it here before changing either side.

**Signing in** means `Authorization: Bearer <token>`, for a person whose role is release officer. Without it the answer is `401`, and with the wrong role `403`.

| Call | Does | Answers |
|---|---|---|
| `POST /api/items` | Takes a tip, email, document, or recording. Stores it, then returns. Calls no model | `202` with `{ "id": "itm_…" }`, `422` if something is wrong with it, `413` over 300 KB |
| `GET /api/items/{id}` | One item: its mark, route, and status. Needs a signed-in person, because it shows the words and the contact | The [envelope](envelope.schema.json), or `404` |
| `GET /api/cases` and `/api/cases/{id}` | The twenty, and one case with its timeline | Fields as in `frontend/people.js`. The list leaves out `trail`. `{id}` is the code, such as `DN-401` |
| `GET /api/events` | Live messages for the operations room, as server-sent events named `hop`. Send `Last-Event-ID` to continue where you were | Hops, below |
| `GET /api/releases` | What is waiting for a release officer. Needs a signed-in person, because it shows the text | Decisions with the exact text to be sent |
| `POST /api/releases/{id}` | `{ "approve": true }`. Needs a signed-in person | `204`, `409` if already decided, or `404` |

## A new item

```json
{ "channel": "web", "text": "I saw him at the ferry.", "caseHint": "DN-408", "contact": "caller 7" }
```

- `channel` and either `text` or `subject` are needed. Also allowed: `office`, `language`, `form`, `messages`.
- Anything else is refused. The sender can't set the mark, the route, or where the item came from.
- Files and audio can't be sent yet. Only their text can.

## A release

```json
{ "id": "rel_…", "itemId": "itm_…", "caseId": "DN-408", "to": "border", "verdict": "tearline", "rule": "Above Secret. Tear line only",
  "human": "before", "level": "Secret", "text": "…", "masked": false, "createdAt": "2026-12-22T03:14:09.120Z" }
```

With `"human": "before"`, nothing is sent until someone approves. With `"after"`, a life was at risk, so it has already been sent and the answer is a review.

## A hop

One message crossing the network. The operations room already plays these, from `frontend/rules/engine.js`.

```json
{ "id": "hop_01H…", "at": "2026-12-22T03:14:09Z", "itemId": "itm_01H…", "caseId": "DN-401",
  "from": "exchange", "to": "border", "kind": "tearline", "says": "Border: tear line only" }
```

- `from` and `to`: `inbox docs calls tips stations classify vault router sentinel officer fbi exchange cia marshals border fusion state local`
- `kind`: `arrive store mark read alert ask ok approve full tearline hold deny act result attack`
- `says` never contains secret text. The operations room is not cleared for everything.
