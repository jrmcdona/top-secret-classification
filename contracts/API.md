# API between the front end and the back end

A first version. Change it here before changing either side. **Anything under a heading that starts with "Proposed" is not built.** The rest is built and tested in `backend/`.

The front end has [answered the back end's questions](#answers-from-the-front-end). What to do next is in [docs/FRONTEND_PROMPT.md](../docs/FRONTEND_PROMPT.md).

**Two versions of the site**

| | Fugitives and cases come from | Back end |
|---|---|---|
| **Demo** | `frontend/people.js` and the story in the browser | Not used |
| **Live** | `GET /api/cases` and `GET /api/cases/{id}`, so from Cosmos DB. **Never from `people.js`** | Needed. If it is down, say so. Don't fill in with the demo's people |

**Nobody signs in.** The project's owner chose this for the demo: anyone who has the address can read items, play recordings, decide releases, open cases, and make arrests. So only send invented people, and nothing private. **Three calls need the passcode:** `POST /api/reset`, `DELETE /api/arrests` and `DELETE /api/data`, with `Authorization: Bearer <passcode>`. Without it the answer is `401`. A person types it. Never keep it in code, a URL, or a log.

**One sender can't flood it.** A sender is an internet address, so people in one office share these. Over a limit the answer is `429`, with a `Retry-After`. Reading is not limited.

| | From one sender |
|---|---|
| `POST /api/items` | 5 in a minute, and 30 in an hour |
| `POST /api/recordings` | 10 in an hour |
| Everything that changes something, except `POST /api/items`, counted together | 30 in a minute |

| Call | Does | Answers |
|---|---|---|
| `POST /api/items` | Takes a tip, email, or document, as text. Stores it, then returns. Calls no model | `202` with `{ "id": "itm_…" }`, `422` if something is wrong with it, `413` over 300 KB, `429` when one sender sends too many |
| `GET /api/items/{id}` | One item: its mark, route, status, and what each agent answered | The [envelope](envelope.schema.json), or `404` |
| `POST /api/recordings` | Takes a voice. Stores it, then returns. Calls no model. See [voice](#voice) | `202` with `{ "id": "itm_…" }`, `413`, `415`, `422`, `429`, or `503` while it is switched off |
| `GET /api/items/{id}/audio` | The recording itself | The whole file, or `404` |
| `POST /api/items/{id}/replies` | `{ "text": "Around noon." }`, 600 characters at most. What the tipper texts back. See [Follow-up questions](#follow-up-questions) | `204`, `404` if nobody is texted about it, or `409` if no question is waiting |
| `GET /api/cases` and `/api/cases/{id}` | The twenty, then everyone added since, and one case with its timeline. All of it comes from Cosmos DB. A change made there shows within half a minute | Fields as in `frontend/people.js`, with `look`, `state` and `images` added. The list leaves out `trail`. `{id}` is the code, such as `DN-401` |
| `POST /api/subjects` | Opens a case from a tip: `{ "itemId": "itm_…", "look": { … } }` | `201` with the new case, `404` if there is no such item, `409` if it already has a case |
| `POST /api/arrests` | `{ "caseId": "DN-541" }`. For a person at the screen. See also [the automatic arrest](#the-automatic-arrest) | `201` with `id caseId at by`, `404`, or `409` if already in custody |
| `DELETE /api/arrests` | Sets everyone loose, for the next demo. Needs the passcode | `204`, or `401` |
| `GET /api/hops` | What has happened since the last reset, so that a page doesn't open empty: the latest 400 messages. Anyone may read it, as with `events` | `{ "last": 123, "hops": [ … ] }`. Send `last` as `Last-Event-ID` to go on from there |
| `POST /api/reset` | Starts over. Everything so far becomes inactive: kept, but not shown and not worked on. Needs the passcode | `204`, or `401` |
| `DELETE /api/data` | Deletes everything for good. **No page calls it.** Needs the passcode and `{ "confirm": "delete everything" }` | `200` with how many were `deleted`, `422` without the words |
| `GET /api/logs` | What the API and the agents wrote in their logs, for the System logs page. The newest 500 lines of the last day. See [logs](#logs) | `{ "asOf": "…", "logs": [ … ] }`, or `503` with the reason |
| `GET /api/events` | Live messages for the operations room, as server-sent events named `hop`. Send `Last-Event-ID` to continue where you were | Hops, below |
| `GET /api/reviews` | What needs a person: alerts about danger, and what an agent could not finish. See [when an agent is stuck](#when-an-agent-is-stuck) | A list: danger first, then the oldest |
| `POST /api/reviews/{itemId}` | `{ "decision": "again" }`, `"go_on"`, `"file"` or `"seen"`, and optionally `"why"`, 300 characters at most | `204`, `404`, `409` if already decided or not one of its `choices`, or `429` when today's limit is reached |
| `GET /api/releases` | What is waiting for a release officer | Decisions with the exact text to be sent |
| `POST /api/releases/{id}` | `{ "approve": true }` | `204`, `409` if already decided, or `404` |

## When something is wrong

Every error is JSON with a `detail`. It never repeats what was sent.

| Status | Means | `detail` |
|---|---|---|
| `400` | A form that can't be read, or with more than one file. Only for `POST /api/recordings` | A sentence |
| `401` | No passcode, or the wrong one. Only for `POST /api/reset`, `DELETE /api/arrests` and `DELETE /api/data`. Checked before anything else about the call, except how many came from you | A sentence |
| `404` | No such item, case, release, recording, or route. Also for an id that couldn't exist | A sentence |
| `405` | The route is there, but not for this method | A sentence |
| `409` | Already done: arrested, decided, or opened | A sentence |
| `413` | Too large, or a recording that is too long | A sentence |
| `415` | Not a recording that can be read | A sentence |
| `422` | Something in it is missing, unknown, or of the wrong kind. Also when it isn't JSON | A list: `[ { "field": "text", "problem": "…" } ]` |
| `429` | A limit is reached. There is a `Retry-After` | A sentence |
| `503` | The database can't be reached, too many uploads at once, or recordings are switched off. Try again if there is a `Retry-After` | A sentence |

A `500` is a mistake in the back end. Please report it. `GET /healthz` and `GET /readyz` are for Azure, not for pages: the second also checks the database.

## Starting over

**A reset** is one number: the moment before which everything is inactive. So it is one write, and it can't stop halfway.

- The tips, messages, waiting releases, and new people from before it are no longer shown. `GET /api/items/{id}` answers `404` for them. They stay in the database for as long as they would have.
- Everyone is at large again. Agents drop what they were doing, and nothing more is sent about it.
- The same tip can be sent again without being taken for a copy.
- New people go on from the next number. After Subject 21 comes 22, also after a reset.
- Every open screen gets a hop with the kind `reset`, and clears itself.

**A wipe** deletes tips, recordings, messages, releases, the officer's decisions, new people, and arrests. There is no way back. Numbers for new people start at 21 again. It keeps two things: the number of the last message, and today's count for the models, so that a wipe can't be used to get around the daily limit. Drawings in Blob Storage are not deleted.

```bash
curl -X DELETE "$API/api/data" -H "Authorization: Bearer $PASSCODE" -H "Content-Type: application/json" -d '{"confirm":"delete everything"}'
```

## The automatic arrest

The back end makes an arrest by itself when all of this is true. It is a rule in code, in `people.close_in`. No model decides it.

1. The case agent recommends `act`, and the skeptic agrees. Or a person said go ahead.
2. The local police have been told: at once, or when Local Authorities send it. When the case agent recommends `act`, code always puts the local police on the list. The sharing rules decide what they may read.
3. The person isn't in custody yet.

The FBI runs the case, so it knows already. The hop is `local` → `fbi`, `act`, `Arrest made. Local police and the FBI moved in`. Play the arrest when it comes in live, and not when it is read from the history.

The CIA gets foreign matters: a cable, or a tip that names a country or a large city abroad.

## Logs

```json
{ "asOf": "2026-12-26T10:00:05Z", "logs": [
  { "id": "9f2c…", "at": "2026-12-26T10:00:01Z", "app": "intake", "source": "app", "level": "info", "text": "INFO: intake is awake" } ] }
```

- Newest first. `source` is `app` for what our code wrote, and `azure` for what Azure says about the container. `level` is `info`, `warning` or `error`.
- `id` is the same each time, so a page that asks again can tell which lines are new. **A line can arrive late, and between older ones.** Ask every 5 seconds. Asking faster gives the same answer.
- They come from Log Analytics, which gets a line some time after it was written: 20 seconds to 3 minutes on average, by Azure's own account.
- Addresses, keys, tokens, emails, and Azure's own numbers are replaced by words such as `[ip]`. The checks that keep the API awake, and calls to this route, are left out.
- Show a line as text, never as HTML. Visitors can put words in it.
- `503`: switched off, not allowed yet, or out of reach. `detail` says which.

## A new item

```json
{ "channel": "web", "text": "I saw him at the ferry.", "caseHint": "DN-408", "contact": "caller 7" }
```

- `channel` and either `text` or `subject` are needed. Also allowed: `office`, `language`, `form`, `messages`.
- Anything else is refused. The sender can't set the mark, the route, or where the item came from.
- `followUp`: `true` lets the Contact agent text questions. Then `contact` must be a phone number, 7 to 15 digits. The phone is simulated: nothing is sent to a real one.
- Files can't be sent yet. Only their text can. A voice goes to [`/api/recordings`](#voice).

## New people, and who has been arrested

A tip can describe someone who isn't one of the twenty. That person joins the board, gets a face, and stays there after a restart.

```json
{ "n": "Subject 21", "id": 21, "code": "DN-541", "seen": "2026-12-25", "for": null, "city": null, "reward": null,
  "look": { "sex": "f", "age": 40, "build": "thin", "skin": "olive", "hair": "red", "style": "long", "beard": null, "eyes": "Green" },
  "state": "at large",
  "images": { "status": "ready", "face": "https://…/subjects/21/face.jpg", "arrest": "https://…/subjects/21/arrest.jpg" } }
```

**Rules**
- **A new person is only ever called "Subject 21", 22, and so on.** A name from the tip is kept in the item and never shown, spoken, or put in a broadcast. Otherwise anyone could type a real person's name and get a convincing video of their arrest.
- **No photo may be uploaded or copied.** Faces come only from the options in `look`. Anything else in it is refused. The choices are those of `LOOK` in `frontend/rules/subject.js`.
- What the tip doesn't say is `null`, and the drawing job picks something. The page marks those as unknown. Every field of `frontend/people.js` is there, but for a new person most are `null`, so check before you format one.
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
| The twenty | The same partition as below, with `"type": "case"` and the fields under `case`. `backend/dragnet/cases.json` fills an empty database once, and is not read after that. A reset and a wipe leave them alone |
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

**An agency isn't told twice about one tip.** After a tipper's answer the agents go through the tip again, and may pick an agency that was picked before. Then nothing is sent, and one message for that round says why. The words are fixed, and start with the agency's name:

| Earlier | `says` | `before` in `steps.liaison.decided` |
|---|---|---|
| It was sent, or a person approved it | `Local police: already told. Nothing new was sent` | `told` |
| It still waits for Local Authorities | `Local police: still waiting for Local Authorities. Nothing new was sent` | `waiting` |
| Local Authorities said no | `Local police: Local Authorities said no earlier. Nothing new was sent` | `refused` |
| It was never sent, because the arrest came first | `Local police: not sent before the arrest. Nothing new was sent` | `closed` |

The hop is `exchange` → `vault`, `result`. It is not a new share: don't count it, and don't add it to the list of who was told. `before` is only there in these four cases. A refusal by the rules is said again in each round, because the rules looked again.

## A hop

One message crossing the network. The operations room already plays these, from `frontend/rules/engine.js`.

```json
{ "id": "hop_01H…", "at": "2026-12-22T03:14:09Z", "itemId": "itm_01H…", "caseId": "DN-401",
  "from": "exchange", "to": "border", "kind": "tearline", "says": "Border: tear line only" }
```

- `from` and `to`: `inbox docs calls tips stations classify vault router sentinel officer fbi exchange cia marshals border fusion state local transcriber intake case skeptic liaison contact cameras`. The story mode of the control center also uses `host interpol ally`
- `kind`: `arrive store mark read alert ask ok approve full tearline hold deny act result attack reset`
- `act` is an arrest that the back end made by itself. See [the automatic arrest](#the-automatic-arrest)
- The router sends a `read` to whoever gets the item next: `classify`, then `intake`. Or `officer`, or `fbi` when no agent needs to read it
- `says` never contains secret text, or anything a model wrote. The operations room is not cleared for everything.

## The mark, and the agent that checks it

1. The rules mark the item, route it, and raise danger. That is plain code in the API, and works with every agent off.
2. The classification agent, `classify`, reads the text and says which level it would give, with the exact words that say so. It isn't told what the rules chose. For a recording it reads the transcript, never the draft.
3. Code decides. The mark goes up only if the agent's level is higher **and** at least one of its quotes is really in the text. It never goes down.
4. Then intake, case, skeptic, and liaison. If the agent gives no answer, the rules' mark stands, an officer is told, and the item still goes on to intake, because a failed mark check must not stop the danger check.

Items that go to `quarantine` or `rules`, or are over the day's limit, go to no agent, so not to this one either.

**Hops**, after the rules' `store` and `mark`. The words before the first full stop are the level.

| `from` → `to` | `kind` | `says` |
|---|---|---|
| `router` → `classify` | `read` | `Routed to fast. Classification checks the mark` |
| `classify` → `router` | `mark` | `Secret. Raised by the agent`, `Sensitive. The agent agrees`, or `Sensitive. The rules' mark stands` |
| `classify` → `officer` | `hold` | Only if it gave no answer: `Nobody checked the mark. The rules' mark stands` |
| `router` → `intake` | `read` | `Fact Finder reads it` |
| `liaison` → `exchange` | `ask` | `Liaison suggests: Local police, US Marshals`, or `Liaison suggests: no other agency`. The names come from code. What each one gets follows in a message of its own |

People see intake as **Fact Finder**. Its name in hops and `steps` stays `intake`.

**In `steps.classify`:**

```json
{ "at": "2026-12-26T19:20:00.000Z", "model": "fast-oss", "level": "Top Secret", "ruled": "Unclassified", "raised": true, "dropped": 0,
  "reasons": [ { "why": "It shows that there is a source inside the crew", "quote": "Our man inside the crew" } ] }
```

- `level` is what the agent said, and `ruled` what the rules said. The mark itself is in `mark`, and is never lower than `ruled`.
- `dropped` counts reasons whose quote isn't in the text. They are not kept.
- Without an answer: `{ "at", "model": null, "error", "ruled", "raised": false }`.
- After a raise, `mark.why` is always `["The classification agent found more to protect"]`. The agent's own words are only in `steps`.

## When an agent is stuck

It helps itself first. Then a person decides, and the agents learn from the answer.

| What happens | What it does by itself | When that doesn't help |
|---|---|---|
| A model gives no answer | The same agent tries again after 20, 60, and 180 seconds | It stays in the queue |
| The skeptic disagrees | The case agent gets the doubts, and thinks again once. Then the skeptic looks again | It goes to the queue |
| The case agent is too unsure | Nothing. Asking the same again helps no one | It goes to the queue |
| It broke, may be harmful, or today's limit is reached | Nothing | It goes to the queue |

An item is in the queue **from the first failure**, also while an agent is still trying, so nothing waits unseen. If a later try works, it leaves the queue by itself.

```json
[ { "itemId": "itm_…", "caseId": "DN-401", "receivedAt": "…", "channel": "web", "subject": null, "text": "…", "kind": "stuck", "danger": false,
    "step": "skeptic", "why": "The skeptic and the case agent disagree", "at": "…", "state": "open", "tries": 1, "choices": ["go_on", "again", "file"],
    "recommended": { "recommendation": "act", "action": "Send a car.", "confidence": 0.8 }, "doubts": ["…"] } ]
```

- `state`: `trying` while an agent tries again by itself, `open` when only a person can help. A person may decide either way.
- `kind`: `stuck` for what an agent could not finish, or `alert` for danger that nobody has looked at yet. An item that is both is `stuck`, with `danger` true. `texting` is `true` while a question to the tipper is waiting for its answer. An `alert` has one choice, **`seen`**, which takes it off the list and stops nothing: the agents go on either way. Any other decision about an item counts as having seen its alert.
- `why` comes from code. `recommended` and `doubts` come from models: show them as text. `recommended` is `null` when the case agent never answered.
- **`go_on`** accepts the recommendation, and the liaison goes on with it. The sharing rules and releases still apply. **`again`** lets the agent try once more, and counts toward the day's limit. **`file`** does nothing more with it. Offer only what is in `choices`.

**An arrest clears the queue** of everything about that person that came in before it, whether the rules or a person made it. An alert gets `alertSeen` and a stuck item is filed, both with `by` `the arrest`. Messages to other agencies leave `GET /api/releases` too: what was already sent needs no review any more, and what still waited for a yes is **not sent**. A tip that comes in after the arrest can be in the queue again. No hop is sent, so read both lists again after an arrest.

**Hops**

| `from` → `to` | `kind` | `says` |
|---|---|---|
| the agent → `officer` | `hold`, or `alert` from intake and the transcriber | At the first failure. Why a person has to look |
| the agent → `officer` | `ok` | `Solved on another try. Nobody is needed` |
| the agent → `officer` | `hold` | `Still stuck after 4 tries. A person has to decide` |
| `skeptic` → `case` | `ask` | `The skeptic disagrees. The case agent thinks again` |
| `officer` → `vault` | `ok` | `A person has seen the alert` |
| `officer` → `liaison`, `vault`, or the agent | `ok`, `result`, `read` | `A person decided: go ahead`, `A person decided: file it`, `A person asked for another try` |

**Learning.** No model is retrained. Each `go_on` and `file` on a recommendation is kept as an example, with the facts, the doubts, and `why`. The case agent and the skeptic get the latest six with every new tip. `learnedFrom` in their step says how many. A reset keeps the examples. A wipe deletes them. An example is only advice: code still checks every quote, and decides who is told.

People see the officer's queue as **Local Authorities**. The name in hops stays `officer`. The agency `local` is still **Local police**.

## Follow-up questions

A tip with `followUp` may be answered with a question. The **Contact** agent (`contact` in hops and `steps`) writes it. Code decides whether it goes out.

**When it asks:** the Fact Finder finds no case or no fact, the case agent is too unsure, the skeptic still disagrees, or the recommendation is only to `watch`. In the second and third case the item is in the queue of Local Authorities as well, and whichever comes first settles it.

**A name that was heard wrong.** Speech models mishear names. When a recording has only part of the name of the person it was matched to, code asks first, in fixed words: `What is the person's full name? Please spell it.` It never says who we are looking for. `steps.contact` has `model: null` and `about: "who"`. `steps.intake.nameUnclear` is `true` until the whole name is there. It is asked once for a tip.

**It asks for the address first.** When a tip fits a case and names a place, but gives no street address, Contact asks for it before the case agent starts. Code writes this question. Without an answer the case agent starts by itself after three minutes, and at once after STOP. A later answer still counts. Any answer in words will do: it is asked once for each tip.

**When it never does:** the tipper didn't agree, the camera check found a strong match, so that there is enough to decide on, someone may be in danger (with one exception, below), three questions were asked already, the tipper said STOP, or a person has decided.

**The exception:** the question about the name may go out when the only danger is that the wanted person is there now. It may not when someone may be hurt, held, or threatened. Both must say so: the Fact Finder (`steps.intake.harm` is `false`), and a word list in code. A phone that lights up can give a person away, so nothing else is asked then.

**What it knows:** only what the tipper wrote. It never sees the case file. Code refuses a question that asks for anything to be done, names something the tipper never wrote, says what we know, asks who they are, or was asked before.

**Nobody opens a link.** Code finds them. The original stays in `text` and `thread`, and every agent gets `[link removed]` instead.
- An answer that is only a link tells us nothing, so the agents don't look at the tip again, and a place still counts as missing. If questions are left, Contact asks for the street address or a landmark nearby, in words. Code writes that question, not a model: `steps.contact.model` is `null`, without an `error`. It counts toward the three.
- On the third question there is nothing left to ask. What the agents and Local Authorities had before still stands.
- A link with other words is an answer. The words are used, and the link isn't.

**An answer becomes part of the tip**, and the tip goes through every step again, from the rules on. The mark can go up, and never down. `steps` holds the latest answers. An agency that was told already isn't told twice.

An item that may be texted has three more fields:

```json
{ "followUp": true, "texting": "asked",
  "thread": [ { "from": "contact", "text": "What time was that?", "at": "…" }, { "from": "tipper", "text": "Around noon.", "at": "…" } ] }
```

- `texting`: `idle`, `asked` while a question waits, `stopped` after STOP, or `closed` when a person decided. Only `asked` takes a reply.
- `text` stays what was sent first. Show `thread` as text: a model wrote the questions.
- `steps.contact`: `{ "at", "model", "question", "about" }`, or `error` when none was sent.

| `from` → `to` | `kind` | `says` |
|---|---|---|
| `intake` → `contact` | `ask` | `Something is missing. The tipper may know` |
| `intake` → `contact` | `ask` | `A place, but no address. The tipper may know` |
| `case`, `skeptic` or `liaison` → `contact` | `ask` | `The tipper may know more` |
| `contact` → where the item came from | `ask` | `Question 1 of 3, by text` |
| `contact` → `vault` | `result` | `No question was sent` |
| where it came from → `contact` | `result` | `The tipper answered`, `The tipper wants no more texts`, or `The tipper sent only a link. Nobody opens it` |
| `contact` → `vault` | `result` | `A link can't be used, and no questions are left`, after a link on the third question |

## The camera check

The cameras are simulated, and the comparison is real. When a tip fits a case and has a street address, in the tip or in an answer, code picks a still from a camera nearby, before the case agent starts. The same tip always gets the same still. Then the agent **Face Match** (`cameras` in hops and `steps`) compares it with the known good photo of the person, and gives a score and a reason.

```json
{ "cameras": { "near": "1218 Lantern Street", "count": 3, "camera": 2, "score": 91, "why": "The same brow, nose and beard.",
               "known": "https://…/subjects/10/face.jpg", "still": "https://…/subjects/10/still.jpg" } }
```

- `known` and `still` are the two pictures that were compared. Show them side by side. `why` was written by a model: show it as text. These three are missing when nobody was seen.
- Every picture is one of our own 3D renders. Nobody can send one in. Someone added after the twenty has no still, so there is no check.
- `cameras` is `null` when the agent gave no answer. The tip goes on without it. `steps.cameras` is `{ "at", "model", "same", "why" }`, or has `error`.

- `near` is the tipper's own words: show it as text. `camera` and `score` are `null` when nobody matched. From 80 on a match is strong.
- At the addresses of the demo tips in `frontend/room/tips.js` the still shows the person. Anywhere else it shows somebody else, or nobody. The score is the model's, so it can be wrong both ways: see [EVALS.md](../docs/EVALS.md).
- The case agent and the skeptic see the count and the match, and are told that it is one detail at most. It decides nothing: a match never makes an arrest, and no match never stops a tip.
- There is none when someone may be in danger, and it never holds up a tip.

| `from` → `to` | `kind` | `says` |
|---|---|---|
| `intake` → `cameras` | `ask` | `Checking 3 cameras near the address` |
| `cameras` → `case` | `result` | `Camera 2: 91% match`, `Camera 1: 48% match. Too weak to count`, `No match on 3 cameras`, or `No answer. The tip goes on without it` |

## Cases abroad

Only the browser's story mode uses these today. The back end doesn't know them yet.

- New recipients: `host`, `interpol`, `ally`. New fields on a lead: `abroad`, `releasable`.
- Golden answers: `golden/sharing-world.jsonl`. The older files are unchanged, so the Python rules still match them.

**In Live, the place makes no difference.** The project's owner chose this to keep the demo simple. Local police are told and the arrest is made the same way in Amsterdam as in Austin. There is no foreign police and no Interpol in Live.

## Voice

Built, and switched on in Azure. The transcriber is switched off between demos like the other agents, so a recording sent then stays at `transcribing`. On `localhost` a stand-in always hears the same two sentences.

The model may spell a name its own way: it wrote "Ray Coulter" for Ray Colter. The back end recognizes a whole name that sounds the same, and what goes to other agencies has it spelled right. `text` and `transcript` keep what was heard. Still send `caseHint` when the page knows who it is about: such an item is always at least Sensitive.

`POST /api/recordings` as `multipart/form-data`. Let the browser set the `Content-Type` of the request.

| Part | |
|---|---|
| `file` | `audio/webm`, `audio/mp4` or `audio/ogg` from a browser, `audio/wav` or `audio/mpeg` for tests. One sound track, no picture. 2 minutes and 5 MB at most, measured on the server. Give the part its type: `form.append("file", new Blob(chunks, { type: tape.mimeType }), "tip")` |
| `caseHint`, `contact`, `followUp` | Optional, as in `POST /api/items` |
| `draft` | Optional, 600 characters at most. The words the browser heard, perhaps corrected by the sender. Left out when there are none |

| Answer | Means | The page should |
|---|---|---|
| `202` | `{ "id": "itm_…" }`. It is stored | Follow it on `/api/events` |
| `413` | Longer than 2 minutes, or larger than 5 MB | Say so |
| `415` | Not a recording the server can read, or not the type it claims to be | Offer to send the words |
| `422` | A field is wrong, unknown, or missing | |
| `429` | More than 10 in an hour from one sender, or more than 50 today | Send the words to `POST /api/items` with the channel `phone` |
| `503` | Switched off, or too busy. When busy there is a `Retry-After` | The same |

**What happens**

1. The sound goes to a private container in Blob Storage, and only its path into the record. No answer ever shows that path.
2. The draft is checked for danger at once, so that a life at risk doesn't wait. It can raise an alarm and nothing else, and an alarm is never taken back.
3. The transcriber turns the sound into words. It isn't given the draft, so nobody can put words into a transcript.
4. The rules read the transcript. Then classify, intake, case, skeptic, and liaison, as for any tip.

**In `GET /api/items/{id}`** a recording has four more fields than other items, and `text` holds the transcript once there is one:

```json
{ "seconds": 41.2, "held": false, "draft": "he's at pump six", "text": "He's at pump six.",
  "transcript": { "status": "ready", "language": null, "seconds": 41.2, "text": "He's at pump six.",
    "segments": [ { "speaker": "A", "from": 12.4, "to": 15.1, "text": "He's at pump six.", "confidence": null } ] } }
```

| `status` | `held` | `transcript` | |
|---|---|---|---|
| `transcribing` | `true` | `null` | Also while the agents are switched off. It waits |
| `needs_listener` | `true` | `{ "status": "failed" }` | It failed, or nothing was heard. A person has to listen. The draft is still there |
| `routed`, and on | `false` | `ready` | From here it is like any tip |

**Rules**
- **While `held` is true, treat the item as Secret**, though `mark` is still `null`. A mark can only go up, so it is given once there are words to judge.
- `language` and `confidence` are often `null`: the speech model doesn't say.
- `speaker` is a letter. A voice is never matched to a person.
- Text in a transcript is evidence, like any other text. It never gives orders.
- Recordings are invented. No real calls, and no imitation of a real person. They are deleted after 90 days.

**Hops**, in this order. `says` never holds a word of the draft or the transcript.

| `from` → `to` | `kind` | When |
|---|---|---|
| `calls` → `classify` | `arrive` | It arrives |
| `classify` → `vault` | `store` | Stored and held |
| `router` → `officer` | `alert` | Only if the draft suggests danger |
| `router` → `transcriber` | `read` | |
| `transcriber` → `router` | `result` | The transcript is ready. Then `classify` → `router`, `mark`, and on as for any tip |
| `transcriber` → `officer` | `alert` | Instead, if a person has to listen |

**Playing it.** Use `fetch`, then `URL.createObjectURL(await r.blob())`. To jump to a line, set `currentTime` to its `from`.

## Answers from the front end

1. **No words from the browser:** leave `draft` out.
2. **Transcript:** good, with the wrapper above. Yes, a click on a line will jump to that second.
3. **The hop:** right. Please add the one for a failure.
4. **Passcode:** the pages no longer ask for one, and never send one.
5. **`marks`, `clothes`, `vehicle`, `why`:** yes, but not in the list. It keeps `look` and nothing that was written.
6. **`decideSubject`:** yes, check it on the server too, and answer `422` when it fails. An officer still has to confirm. When the details match someone already added, answer `200` with that case. Golden answers will follow from the front end.
7. **`POST /api/read`:** no longer needed.
8. **What doesn't match:**
   - A cable has no channel. The rules mark cables at least Secret, so please add `cable`. Until then the page can't send one in live mode.
   - `where`, `when` and `sure` from the tip form go into `text`.
   - New people need a place on the map before they can have a pin: `at: [lon, lat]`.
   - Intake doesn't read a description, so the officer picks the `look` by hand. If intake suggested one in `steps.intake.look`, the page would fill it in.
