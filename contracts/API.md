# API between the front end and the back end

A first version. Change it here before changing either side. **Anything under a heading that starts with "Proposed" is not built.** The rest is built and tested in `backend/`. New people, arrests, and `state` and `images` on a case are not deployed yet.

The back end has [questions for the front end](#questions-for-the-front-end).

**Signing in** means `Authorization: Bearer <token>`, where the token is the release officer's passcode. Without it the answer is `401`.

| Call | Does | Answers |
|---|---|---|
| `POST /api/items` | Takes a tip, email, document, or recording. Stores it, then returns. Calls no model | `202` with `{ "id": "itm_…" }`, `422` if something is wrong with it, `413` over 300 KB |
| `GET /api/items/{id}` | One item: its mark, route, status, and what each agent answered. Needs a signed-in person, because it shows the words and the contact | The [envelope](envelope.schema.json), or `404` |
| `GET /api/cases` and `/api/cases/{id}` | The twenty, then everyone added since, and one case with its timeline. The site asks here first, and uses `frontend/people.js` only when the back end is down | Fields as in `frontend/people.js`, with `look`, `state` and `images` added. The list leaves out `trail`. `{id}` is the code, such as `DN-401` |
| `POST /api/subjects` | Opens a case from a signal: `{ "itemId": "itm_…", "look": { … } }`. Needs a signed-in person | `201` with the new case, `404` if there is no such item, `409` if it already has a case |
| `POST /api/arrests` | `{ "caseId": "DN-541" }`. Needs a signed-in person. No agent may call it | `201` with `id caseId at by`, `404`, or `409` if already in custody |
| `DELETE /api/arrests` | Sets everyone loose, for the next demo. Needs a signed-in person | `204` |
| `GET /api/events` | Live messages for the operations room, as server-sent events named `hop`. Send `Last-Event-ID` to continue where you were | Hops, below |
| `GET /api/releases` | What is waiting for a release officer. Needs a signed-in person, because it shows the text | Decisions with the exact text to be sent |
| `POST /api/releases/{id}` | `{ "approve": true }`. Needs a signed-in person | `204`, `409` if already decided, or `404` |

## A new item

```json
{ "channel": "web", "text": "I saw him at the ferry.", "caseHint": "DN-408", "contact": "caller 7" }
```

- `channel` and either `text` or `subject` are needed. Also allowed: `office`, `language`, `form`, `messages`.
- Anything else is refused. The sender can't set the mark, the route, or where the item came from.
- Files and audio can't be sent yet. Only their text can. For audio, see [the proposal](#proposed-voice).

## New people, and who has been arrested

A signal can describe someone who isn't one of the twenty. That person joins the board, gets a face, and stays there after a restart.

```json
{ "n": "Subject 21", "id": 21, "code": "DN-541", "seen": "2026-12-25", "for": null, "city": null, "reward": null,
  "look": { "sex": "f", "age": 40, "build": "thin", "skin": "olive", "hair": "red", "style": "long", "beard": null, "eyes": "Green" },
  "state": "at large",
  "images": { "status": "ready", "face": "https://…/subjects/21/face.jpg", "arrest": "https://…/subjects/21/arrest.jpg" } }
```

**Rules**
- **A new person is only ever called "Subject 21", 22, and so on.** A name from the signal is kept in the item and never shown, spoken, or put in a broadcast. Otherwise anyone could type a real person's name and get a convincing video of their arrest.
- **No photo may be uploaded or copied.** Faces come only from the options in `look`. Anything else in it is refused. The choices are those of `LOOK` in `frontend/rules/subject.js` on `control-center`.
- What the signal doesn't say is `null`, and the drawing job picks something. The page marks those as unknown. Every field of `frontend/people.js` is there, but for a new person most are `null`, so check before you format one.
- `sex`, `skin` and the rest describe an invented character for drawing. They are never used to decide who is dangerous, who matches, or who is told.

| `look` | One of these, or `null` |
|---|---|
| `sex` | `f m` |
| `age` | 18 to 95 |
| `build` | `thin average heavy muscular` |
| `height` | `short average tall` |
| `skin` | `pale fair olive tan brown deep` |
| `hair` | `black dark brown red blond gray white` |
| `style` | `short long slick curly bun buzz bald hood` |
| `beard` | `none stubble short full mustache` |
| `eyes` | `Blue Green Brown Gray Hazel` |

- `state` is `at large` or `in custody`.
- `images.status` is `drawing`, `ready`, or `failed`. Show a silhouette unless it is `ready`. The twenty are always `ready`, `look` is `null` for them, and their images are paths on the site: `assets/1.jpg` and `assets/walk-1.jpg`.

**Where it is kept**

| What | Where |
|---|---|
| The twenty | `backend/dragnet/cases.json`, made from `frontend/people.js` |
| New people and their `look` | Cosmos DB, container `hops`, partition key `/stream`, in the partition `people`, with `"type": "subject"`. Never forgotten |
| Arrests: who, when, by whom | The same partition, with `"type": "arrest"`. Only ever added to, so setting everyone loose adds a record too |
| Images | Azure Blob Storage, container `subjects`, at `<number>/face.jpg` and `<number>/arrest.jpg`. The record holds only the path |

One partition, so that a number is never given twice and nobody is arrested twice. An earlier version of this page named containers `cases` and `decisions`. They don't exist.

**Drawing a face** runs as a separate job, never inside the API. The job isn't built yet. `tools/faces/` makes the portrait in about a minute and the arrest shot in about two, on two CPU cores. `python -m dragnet.images 21 face.jpg arrest.jpg` then stores them and shows them on the case. If drawing fails, the silhouette stays, and the case works without a face. Limit it to a few a day, because each one uses paid compute.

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

- `from` and `to`: `inbox docs calls tips stations classify vault router sentinel officer fbi exchange cia marshals border fusion state local intake case skeptic liaison`
- `kind`: `arrive store mark read alert ask ok approve full tearline hold deny act result attack`
- `says` never contains secret text, or anything a model wrote. The operations room is not cleared for everything.

## Proposed: voice

Not built. This is the front end's proposal from `control-center`, with what the back end adds.

`POST /api/items` as `multipart/form-data`: `item` (the JSON it takes today, plus `seconds`) and `audio` (`webm`, `mp4` or `wav`, 60 seconds and 5 MB at most). It answers `202` with `{ "id": "itm_…" }` at once, `413` if the audio is too large, or `415` if it isn't one of those.

1. The audio goes to Azure Blob Storage, and its address into the Cosmos DB record. It is given out only through a short-lived link, and only to someone signed in and cleared for the item.
2. The browser's words, if there are any, are checked for danger at once. They are a draft.
3. The router sends the item to `speech`. That rule exists already. A new agent, the transcriber, makes the transcript again on the server. Both versions are kept, and a `hop` is sent when it is ready.
4. The rules read the new words: secrecy mark, danger, planted orders, copies, and a new route. Then intake, case, skeptic, and liaison, as for any tip.

```json
{ "transcript": [ { "speaker": "A", "from": 12.4, "to": 15.1, "text": "He's at pump six." } ], "draft": "he's at pump six" }
```

**Rules**
- **Until the server's transcript is ready, the item is held as Secret.** The rules can't read audio, and with no words they would call it Unclassified.
- **If transcribing fails, a person listens to it.** It is never dropped.
- Text in a transcript is evidence, like any other text. It never gives orders.
- Recordings are invented. No real calls, and no imitation of a real person.

## Questions for the front end

Answer here, under each question, or change what it is about.

1. Without words from the browser, is `text` left out or empty? We suggest left out, and allowed only when `audio` is there.
2. Does the transcript above suit you, and do you jump to the second where something was said?
3. The hop for a finished transcript: is `from` `transcriber`, `to` `router`, `kind` `result` right for the operations room?
4. Where does the officer type the passcode, and how long does the page remember it? It must never be in the code, a URL, or the repo.
5. `POST /api/subjects` takes only `itemId` and `look`. Your `subject` also has `marks`, `clothes`, `vehicle`, and `why`. They are free text and may hold a name, and `GET /api/cases` is public. Should they be kept for signed-in people only?
6. `decideSubject` decides whether to open a case. Today the officer does, by calling `POST /api/subjects`. Should the server check the same rules too? Then they need a Python version and golden answers.
7. Do you still need `POST /api/read`, now that the intake agent reads every item?
8. Which fields on this page don't match what your pages use today?
