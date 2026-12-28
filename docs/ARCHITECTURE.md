# Architecture

How Dragnet turns a flood of emails, documents, web tips, and calls into a few decisions for a person. The scenarios (S1 to S18) and requirements (F1 to F14) are in [REQUIREMENTS.md](REQUIREMENTS.md).

**Status:** the website, the control center, and the rules for classification, routing, sharing, and Sentinel exist in this repo, with their first evals. The API and eight agents (contact, transcriber, classify, intake, cameras, case, skeptic, liaison) exist in [`backend/`](../backend/), each in its own container, on Cosmos DB. The control center runs on it in **Live**, and plays its own story in **Demo**. The inbox, identity, and coordinator agents, and the readers for forms and documents, are a design and haven't been built.

- [The whole system](#the-whole-system)
- [Life of one item](#life-of-one-item)
- [Routing](#routing)
- [How the agencies share](#how-the-agencies-share)
- [Sentinel](#sentinel)
- [Agents](#agents)
- [Data in Cosmos DB](#data-in-cosmos-db)
- [When things break](#when-things-break)
- [Security](#security)
- [Decisions](#decisions)
- [Build order](#build-order)

## What happens to an incoming tip

![A tip goes from arrival through the rules and the AI agents to the agencies, and ends in an arrest or a case folder. Contact texts the tipper when something is missing. When there is a street address, the agent Face Match compares the known photo with a still from a simulated camera. Local Authorities, a person, step in when someone is in danger, an agent gives no answer, the case agent is too unsure, the skeptic disagrees, or a report needs approval.](tip-workflow.png)

This is the usual path. It leaves out quarantine, items that need no agent, tips that the case agent discards, and the daily limit.

**A voice recording is written down twice.** While someone speaks, their browser shows a quick draft, which is often wrong. After they send it, the Transcriber, an AI model, listens to the sound itself and writes the accurate version. The agents only read that one. The draft is there to spot danger early.

1. **Rules and Classification** mark it. The rules look for danger too, and choose a route.
2. **The Fact Finder** takes out the facts and the case.
3. **The address.** If a tip names a place but no street address, and the tipper agreed to texts, Contact asks for it first. Without an answer it goes on after three minutes.
4. **The camera check.** With a street address, code picks a still from a simulated camera nearby, and the agent **Face Match** compares it with the known good photo of the person. The score is one detail for the agents, and decides nothing.
5. **The case agent** recommends, and **the skeptic** looks for what is wrong. If they disagree, the case agent thinks again once.
6. **The liaison** picks the agencies. The sharing rules decide what each may read. When the recommendation is to act, code always adds the local police.
7. **The ending.** If the case agent says act, the skeptic agrees or a person says go ahead, and the local police have been told, code makes the arrest, anywhere in the world. Otherwise the page shows a case folder: filed, waiting for Local Authorities, or kept on file.

If a tip is stuck, it goes to **Local Authorities**, which is what people see for the officer in this document. Contact may ask the tipper at the same time. Whichever comes first settles it. An answer becomes part of the tip, and every step runs again.

## The whole system

```mermaid
flowchart LR
  subgraph In[Sources]
    E[Inbox]; D[Documents]; W[Web, text, social]; P[Phone recordings]
  end
  E & D & W & P --> G[Intake API<br/>gives a number, stores first]
  G --> B[(Blob Storage<br/>originals)]
  G --> C[(Cosmos DB)]
  C -- next: mark --> CL[Classification<br/>marks it first]
  CL --> R{Router}
  R -- danger --> H[Human alert]
  R --> EP[Endpoints<br/>rules, readers, models]
  EP --> C
  C -- new facts --> A[Case agents<br/>one per fugitive]
  A --> S[Skeptic] --> Q[Approval screen]
  H --> Q
  Q --> C
```

| Part | Runs on | Job |
|---|---|---|
| Intake API | Azure Container Apps | Accepts items, gives a number, stores them. Calls no model |
| Workers | Azure Container Apps | Route items and run the steps |
| Workflow engine | A `next` field on each item, claims that run out, and the change feed | Remembers which steps are done, retries, and waits for people |
| Models | Microsoft Foundry | Reading, matching, arguing |
| Readers | Content Understanding, Document Intelligence | Audio and documents to text and fields |
| Database | Azure Cosmos DB for NoSQL | Items, facts, cases, decisions |
| Files | Azure Blob Storage | Recordings, and drawn faces. Original emails and scans later |
| Tracing | Application Insights | One trace for each item, from arrival to decision |

## Life of one item

```mermaid
sequenceDiagram
  participant S as Caller
  participant I as Intake API
  participant DB as Cosmos DB
  participant R as Router
  participant T as Transcriber
  participant M as Model
  participant H as Local Authorities
  S->>I: 40-second recording
  I->>DB: envelope, status "received"
  I-->>S: tip number
  DB->>R: queue
  R->>T: route "speech"
  T-->>DB: transcript with times
  R->>R: danger check on the transcript
  R->>H: "He's at the next pump"
  R->>M: route "fast": pull out the facts
  M-->>DB: facts, each with a time in the audio
```

The danger check runs **twice** on audio: on arrival, using whatever is known, and again when there are words to read.

### The envelope

Every source becomes this record before anything else happens. The agents never need to know which system an item came from.

```json
{
  "id": "itm_01HZX", "channel": "phone", "office": "tulsa",
  "receivedAt": "2026-12-22T03:14:09Z",
  "contentHash": "sha256:…", "blob": "raw/2026/12/22/itm_01HZX.wav",
  "mime": "audio/wav", "language": null, "seconds": 41, "pages": null,
  "text": null, "from": "anonymous", "caseHint": "DN-401",
  "status": "received"
}
```

## Routing

Routing answers one question: **what is the cheapest endpoint that can handle this item safely?** It is plain code, in [`frontend/rules/router.js`](../frontend/rules/router.js), with its settings in [`frontend/rules/routes.js`](../frontend/rules/routes.js). The same item always takes the same route, so a failure can be repeated and fixed.

```mermaid
flowchart TD
  X[Item] --> U{Danger?}
  U -- yes --> HN[human-now] 
  U -- no, or also --> J{Tries to give<br/>orders to the system?}
  J -- yes --> QU[quarantine]
  J -- no --> K{What is it?}
  K -- audio --> SP[speech]
  K -- known form --> FO[form]
  K -- other file --> DO[document]
  K -- text --> L{How hard?}
  L -- copy or empty --> RU[rules]
  L -- short and simple --> FA[fast]
  L -- long, conflicting,<br/>or an identity question --> RE[reason]
```

| Endpoint | What's behind it | Used for | If it fails |
|---|---|---|---|
| `human-now` | Alert to Local Authorities | S6, any channel | Second officer after 60 seconds. A design |
| `quarantine` | Holding area, read by a model with no tools | Suspected planted instructions | A person reads it |
| `rules` | Code only | Copies, empty items, spam | `fast` |
| `form` | Document Intelligence | Booking sheets and other known forms | `document` |
| `document` | Content Understanding | Scans, mixed files, photos of paper | A person reads it |
| `speech` | The transcriber, with a speech model in Foundry | S4 | A person listens |
| `fast` | Small model in Foundry | Short tips, email facts, single-thread summaries | `reason` |
| `reason` | Larger model in Foundry | S1 briefs for a whole inbox, S5, S7, conflicts | A person decides |

**Three rules on top**

1. **Danger never waits.** An item can go to `human-now` and carry on down its normal route.
2. **One step up, then a person.** A result under the confidence limit moves up one endpoint. If it's still low, a person gets it. There are no loops.
3. **Readers feed back in.** What `speech`, `form`, and `document` produce is text, and that text is routed again.

**Why not let Foundry's model router do it?** It picks a model for a prompt. It doesn't know that a whispered call matters more than a long memo, and it can't choose a person. So our router picks the *kind* of endpoint. Foundry's router can sit behind `fast` or `reason`, if the evals show that it helps.

## How the agencies share

The FBI and the CIA don't connect to each other, and neither connects to the states. Everything passes through **the Exchange**, which decides for each receiver. The rules are in [`frontend/rules/policy.js`](../frontend/rules/policy.js). See it run in the [control center](../frontend/ops.html).

```mermaid
flowchart LR
  CIA[CIA files<br/>Top Secret] --> X{The Exchange}
  FBI[FBI files] --> X
  X -- needs a person --> O[Release officer] --> X
  X -- full or tear line --> F2[FBI]
  X -- foreign link only --> C2[CIA]
  X --> M[Marshals, Border, fusion centers<br/>up to Secret]
  X --> S[State and local police<br/>up to Sensitive]
  SE[Sentinel] -. watches .- X
```

The checks run in this order, and the first one that applies decides:

| # | Check | Answer |
|---|---|---|
| 1 | The CIA, and nothing foreign in it | Refused |
| 2 | The receiver has no need to know | Refused |
| 3 | No source behind the claim | Held |
| 4 | Life at risk, and the receiver can act | Sent now. A tear line if it's above their level |
| 5 | The originator must agree, and hasn't | Held, and the originator is asked |
| 6 | Above the receiver's level | Tear line, or held if none is written |
| 7 | Everything else | Full report |

Anything Secret or above waits for a release officer, except when a life is at risk.

**What AI does here:** it proposes who needs to know, and drafts the tear line. **What it doesn't do:** decide. The rules decide, and a person releases. After an agent drafts a tear line, code checks that it doesn't contain the source.

**In the database,** each agency gets its own database and identity. The Exchange is the only service that can read more than one. This isn't built yet: today all of them share one. A mistake in one agent then can't open another agency's files.

This is a simplified model for a story, not a real rulebook. The main line is real: by law, the CIA has [no police, subpoena, or law enforcement powers](https://www.intel.gov/how-the-ic-works/our-organizations/cia).

## Sentinel

Sentinel is the cyber security watch. Code makes the first check on each message, so it is fast and works in an outage. Later, a model explains the alarm to a person and looks for slower patterns.

| It catches | How | It does |
|---|---|---|
| Forged message | Signature is wrong | Cuts the line |
| Repeated message | Same ID seen before | Destroys the copy |
| Planted order | Orders to the machine inside a text | Holds it for a person |
| Spill | Marked above the receiver's level | Destroys it before delivery |
| Leak | A tear line names its source | Destroys it before delivery |
| Bulk download | More than 12 requests in a minute | Cuts the line |

It has no access to case files and can't open a line again by itself. In Azure, it reads message metadata from Application Insights and Microsoft Sentinel.

## Agents

**Built**, each in its own container:

| Agent | Reads | May write | Model | If it fails |
|---|---|---|---|---|
| Transcriber | The recording | A transcript | `speech` | A person listens |
| Classification | That tip | A mark, with quotes. Code can raise the mark because of it, never lower it | `fast-luna`, then `fast-oss` | The rules' mark stands |
| Fact Finder (`intake`) | That tip, and the list of names | Facts with quotes, the case, danger | `fast-luna`, then `fast-oss` | A person reads it now |
| Face Match (`cameras`) | The known good photo and one still. Nothing of the tip or the case | A score, and why | `fast-luna`, then `reason-sol` | The tip goes on without it |
| Case agent | Its case, the facts, the camera check, earlier decisions by people | Act, watch, or discard, and how sure | `reason-sol` | A person decides |
| Skeptic | The same, and the recommendation without its reasons | Doubts, and whether it agrees | `fast-oss`, then `fast-luna` | A person decides |
| Liaison | The case, the facts, the recommendation | Which agencies, a report, and a tear line | `reason-sol` | A person writes it |
| Contact | Only what the tipper wrote. Never the case file | One question at a time, three at most | `fast-luna`, then `fast-oss` | Nothing is asked |

Names like `fast-luna` are deployments in [`infra/models.bicep`](../infra/models.bicep). `reason-grok` and `embed-small` are deployed as well, and not used yet.

**Code, not agents:** the Router, the sharing rules, Sentinel, and the automatic arrest. Contact's questions about an address, a link, or a name that was heard wrong are written by code too.

**A design, not built:**

| Agent | How many | Reads | May write | Endpoint |
|---|---|---|---|---|
| Inbox | One per office | The office's mail facts | A brief | `reason` |
| Identity | One per possible match | Two sets of facts | A verdict with reasons | `reason` |
| Coordinator | One | Summaries only | Links between offices | `reason` |
| Sentinel's second look | One | Message metadata, never case files | Slower patterns | `fast` |

In the full design, the case agent is an actor, like the stars and planes in the [actors](https://github.com/jrmcdona/actors) projects: private state, a mailbox, and one message at a time. The other ideas carry over too. A busy endpoint pushes back, as in Manhattan at Night. A restarted agent rebuilds itself from the database, as a plane asks `who_am_i`.

## Data in Cosmos DB

| Container | Partition key | Holds | Kept |
|---|---|---|---|
| `items` | `/id` | Envelope, mark, route, status, what each agent answered, and whose turn is `next` | 90 days |
| `hops` | `/stream` | Every message that crossed the network, numbered, and the counters. In the partition `people`: new people and arrests | 90 days. People and arrests for good |
| `releases` | `/itemId` | What may be sent, with its exact text, who approved it, and what people decided about stuck tips, for the agents to learn from | For good |

The cases are in `hops` too, in the partition `people`. Later: `facts` and `inbox`.

- **All hops share one partition**, so the counter and the hops can be written together and no number is skipped. That limits how many can be added in a second. Split the stream before a real load.
- **Reset** hides everything so far and deletes nothing: a marker in `hops` says from when on things count. **`DELETE /api/data`** deletes.
- **A release and its decision share a partition**, so two officers can't both decide.
- **Nothing in the database stops someone with write access from changing a decision.** Only the code never does.

A fact, later:

```json
{
  "id": "fct_88", "office": "tulsa", "itemId": "itm_01HZX", "caseId": "DN-401",
  "kind": "sighting", "text": "White Ford pickup at pump 6",
  "source": { "type": "audio", "from": 12.4, "to": 15.1 },
  "confidence": 0.82, "endpoint": "fast", "model": "…", "promptVersion": "facts-3",
  "embedding": ["…"]
}
```

- **The change feed only wakes an agent.** What to do is always read from the items, so a missed or repeated wake-up does no harm.
- **S7 will use vector search** on `facts`, in the same database as the records.

## When things break

| What happens | What the system does | Proved by |
|---|---|---|
| An agent gets no answer | It tries again after 20, 60, and 180 seconds. A person can decide meanwhile | `test_review.py` |
| The tipper never answers | The case agent starts after three minutes without the address | `test_address.py` |
| Face Match gives no answer | The tip goes on without it | `test_cameras.py` |
| A worker dies in the middle of an item | Another one continues from the last finished step | Kill test |
| A model hangs | Timeout, one retry, then one endpoint up | Freeze test |
| Foundry is down | `human-now` and `rules` still work. The rest waits in Cosmos DB | Outage test |
| 3,000 tips in an hour | Tips are stored at once and worked through at a fixed rate, urgent ones first | Load test |
| The same tip 400 times | Grouped by content, counted as one source | Eval case |
| An agent loops | Limit on steps and spending for each item, then a person | Budget test |

A model call can be paid for twice if a worker dies between the answer and the save. A finished step is never repeated, and an alert or approval is never sent twice, because each has its own fixed ID.

## Security

- **Items are evidence, not instructions.** Agents that read raw items have no tools and can only return fields from a fixed schema.
- **Access is enforced by a data service**, which adds the office filter to every query. Agents don't hold database credentials.
- **Nobody opens a link** from a tipper, and no model sees one.
- **No keys in code.** Services sign in with managed identities.
- **Only the approval service can record a decision**, and only a person at the screen makes one. In this demo nobody signs in, so that can be anyone with the link. Only a reset, setting everyone loose, and deleting everything need a passcode. One sender can post 5 tips in a minute and 30 in an hour. Before real use, sign-in has to come back.
- **Before this ever touched real data** it would need legal review, call recording consent, privacy and bias reviews, and an owner accountable for errors. None of that is in scope.

## Decisions

| Decision | Instead of | Because |
|---|---|---|
| Python | .NET, Rust, TypeScript | Good libraries for documents and models, and speed isn't the problem at this size |
| Cosmos DB for records | Supabase, planned earlier | The agents run in separate containers in Azure. The change feed wakes them, their own identity signs them in, and the free tier is enough |
| A `next` field and claims | Durable Task, or a queue service | It shows how the parts work, and an item and its next step are saved in one write. Look again when a workflow needs long waits or branches |
| Routing in code | A model that routes | Repeatable, free, testable, and it works in an outage |
| Danger check in code first, then a model | A model only | Code can't be down. But the evals show that code alone misses too much |
| Skeptic on a different model | The same model twice | Two copies tend to make the same mistake |
| No Copilot CLI in the pipeline | Copilot agents reading leads | It is built for code and terminals. It fits building and repairing this system |

## Build order

1. **The world:** 2,000 invented items with an answer key.
2. **Intake and the database:** envelope, storage, queue. *Done, for text and recordings.*
3. **S3 online tips, end to end.** *Done.*
4. **S4 calls.** *Done.* **S2 documents:** only their text, so far.
5. **S1 inbox briefs.**
6. **Kill, freeze, outage, and load tests on Azure.**
7. **S8:** the case agent, the skeptic, and approvals. *Done.* **S5 and S7** are next.

## Sources

- [Choosing a document tool](https://learn.microsoft.com/en-us/azure/ai-services/content-understanding/choosing-right-ai-tool) and [audio in Content Understanding](https://learn.microsoft.com/en-us/azure/ai-services/content-understanding/audio/overview)
- [Model router in Foundry](https://learn.microsoft.com/en-us/azure/foundry/openai/concepts/model-router-models)
