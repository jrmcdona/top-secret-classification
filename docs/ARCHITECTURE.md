# Architecture

How Dragnet turns a flood of emails, documents, web leads, and calls into a few decisions for a person. The scenarios (S1 to S11) and requirements (F1 to F14) are in [REQUIREMENTS.md](REQUIREMENTS.md).

**Status:** the website, the operations room simulation, and the rules for classification, routing, sharing, and Sentinel exist in this repo, with their first evals. The Azure parts are a design and haven't been built. They belong in [`backend/`](../backend/), and [BACKEND_PROMPT.md](BACKEND_PROMPT.md) starts that work.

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

## The whole system

```mermaid
flowchart LR
  subgraph In[Sources]
    E[Inbox]; D[Documents]; W[Web, text, social]; P[Phone recordings]
  end
  E & D & W & P --> G[Intake API<br/>gives a number, stores first]
  G --> B[(Blob Storage<br/>originals)]
  G --> C[(Cosmos DB)]
  C -- change feed --> CL[Classification<br/>marks it first]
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
| Workflow engine | Durable Task | Remembers which steps are done, retries, and waits for people |
| Models | Microsoft Foundry | Reading, matching, arguing |
| Readers | Content Understanding, Document Intelligence | Audio and documents to text and fields |
| Database | Azure Cosmos DB for NoSQL | Items, facts, cases, decisions |
| Files | Azure Blob Storage | Original emails, scans, and audio |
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
  participant H as Duty officer
  S->>I: 40-second recording
  I->>DB: envelope, status "received"
  I-->>S: tip number
  DB->>R: change feed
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
| `human-now` | Alert to the duty officer | S6, any channel | Second officer after 60 seconds |
| `quarantine` | Holding area, read by a model with no tools | Suspected planted instructions | A person reads it |
| `rules` | Code only | Copies, empty items, spam | `fast` |
| `form` | Document Intelligence | Booking sheets and other known forms | `document` |
| `document` | Content Understanding | Scans, mixed files, photos of paper | A person reads it |
| `speech` | Content Understanding, audio | S4 | A person listens |
| `fast` | Small model in Foundry | Short leads, email facts, single-thread summaries | `reason` |
| `reason` | Larger model in Foundry | S1 briefs for a whole inbox, S5, S7, conflicts | A person decides |

**Three rules on top**

1. **Danger never waits.** An item can go to `human-now` and carry on down its normal route.
2. **One step up, then a person.** A result under the confidence limit moves up one endpoint. If it's still low, a person gets it. There are no loops.
3. **Readers feed back in.** What `speech`, `form`, and `document` produce is text, and that text is routed again.

**Why not let Foundry's model router do it?** It picks a model for a prompt. It doesn't know that a whispered call matters more than a long memo, and it can't choose a person. So our router picks the *kind* of endpoint. Foundry's router can sit behind `fast` or `reason`, if the evals show that it helps.

## How the agencies share

The FBI and the CIA don't connect to each other, and neither connects to the states. Everything passes through **the Exchange**, which decides for each receiver. The rules are in [`frontend/rules/policy.js`](../frontend/rules/policy.js). See it run in the [operations room](../frontend/ops.html).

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

**In Azure,** each agency gets its own Cosmos DB account and identity. The Exchange is the only service that can reach more than one. A mistake in one agent then can't open another agency's files.

This is a simplified model for a story, not a real rulebook. The main line is real: by law, the CIA has [no police, subpoena, or law enforcement powers](https://www.intel.gov/how-the-ic-works/our-organizations/cia).

## Sentinel

Sentinel is the cyber security agent. Code makes the first check on each message, so it is fast and works in an outage. A model then explains the alarm to a person and looks for slower patterns.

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

| Agent | How many | Reads | May write | Endpoint |
|---|---|---|---|---|
| Intake | One per item | That item | Facts | `fast` |
| Inbox | One per office | The office's mail facts | A brief | `reason` |
| Case | One per fugitive, asleep until there's news | Its case and matching facts | Timeline, recommendations | `fast`, then `reason` |
| Identity | One per possible match | Two sets of facts | A verdict with reasons | `reason` |
| Skeptic | One per match or recommendation | The same evidence, but not the first agent's reasoning | Objections | `reason`, a different model |
| Coordinator | One | Summaries only | Links between offices | `reason` |
| Liaison | One per agency | Its own agency's lead | Who needs it, and a draft tear line | `reason` |
| Sentinel | One | Message metadata, never case files | Alarms, cut lines | Code, then `fast` |

The case agent is an actor, like the stars and planes in the [actors](https://github.com/jrmcdona/actors) projects: private state, a mailbox, and one message at a time. The other ideas carry over too. A busy endpoint pushes back, as in Manhattan at Night. A restarted agent rebuilds itself from the database, as a plane asks `who_am_i`.

## Data in Cosmos DB

Files stay in Blob Storage. Cosmos DB holds records, facts, and state.

| Container | Partition key | Holds | Kept |
|---|---|---|---|
| `items` | `/id` | Envelope, route, status, steps done | 90 days |
| `facts` | `/office` | One fact with its source and its embedding | With the case |
| `cases` | `/caseId` | Case, timeline, matches, recommendations | For good |
| `decisions` | `/caseId` | Who approved what, and what they saw. Only ever added to | For good |
| `inbox` | `/office` | Briefs, by day | 1 year |
| `evals` | `/suite` | Eval runs and scores | For good |

```json
{
  "id": "fct_88", "office": "tulsa", "itemId": "itm_01HZX", "caseId": "DN-401",
  "kind": "sighting", "text": "White Ford pickup at pump 6",
  "source": { "type": "audio", "from": 12.4, "to": 15.1 },
  "confidence": 0.82, "endpoint": "fast", "model": "…", "promptVersion": "facts-3",
  "embedding": ["…"]
}
```

- **The change feed starts the work.** A new item or fact wakes the router or the case agent. It can deliver the same change more than once, so each step checks whether it has already been done.
- **A case and its timeline share a partition**, so they can be updated in one transaction.
- **S7 uses hybrid search** on `facts`: words and meaning together, in the same database as the records.
- **Watch `facts`.** One office is one partition. Before an office nears the 20 GB limit of a logical partition, split the key by month.

## When things break

| What happens | What the system does | Proved by |
|---|---|---|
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
- **No keys in code.** Services sign in with managed identities.
- **Only the approval service can record a decision**, and it needs a signed-in person.
- **Before this ever touched real data** it would need legal review, call recording consent, privacy and bias reviews, and an owner accountable for errors. None of that is in scope.

## Decisions

| Decision | Instead of | Because |
|---|---|---|
| Cosmos DB for records and search | A separate search index | One place to write, and nothing to keep in sync |
| Durable Task for workflows and case actors | Orleans, suggested earlier | It has actors *and* long workflows with human waits, and an extension for Microsoft Agent Framework |
| Routing in code | A model that routes | Repeatable, free, testable, and it works in an outage |
| Danger check in code first, then a model | A model only | Code can't be down. But the evals show that code alone misses too much |
| Skeptic on a different model | The same model twice | Two copies tend to make the same mistake |
| No Copilot CLI in the pipeline | Copilot agents reading leads | It is built for code and terminals. It fits building and repairing this system |

## Build order

1. **The world:** 2,000 invented items with an answer key.
2. **Intake and Cosmos DB:** envelope, storage, change feed.
3. **S3 online leads, end to end.** The simplest channel, with the router and one model.
4. **S4 calls and S2 documents.**
5. **S1 inbox briefs.**
6. **Kill, freeze, outage, and load tests on Azure.**
7. **S5, S7, S8:** the case agents, the skeptic, and approvals.

## Sources

- [Cosmos DB overview](https://learn.microsoft.com/en-us/azure/cosmos-db/overview) and [vector search](https://learn.microsoft.com/en-us/azure/cosmos-db/vector-search)
- [Choosing a document tool](https://learn.microsoft.com/en-us/azure/ai-services/content-understanding/choosing-right-ai-tool) and [audio in Content Understanding](https://learn.microsoft.com/en-us/azure/ai-services/content-understanding/audio/overview)
- [Model router in Foundry](https://learn.microsoft.com/en-us/azure/foundry/openai/concepts/model-router-models)
- [Durable extension for Agent Framework](https://learn.microsoft.com/en-us/agent-framework/integrations/durable-extension)
