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
