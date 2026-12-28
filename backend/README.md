# Back end

The API in [contracts/API.md](../contracts/API.md) and eight agents, in Python. Each runs in a container of its own, from one image. They share nothing but Cosmos DB.

```text
tip -> api -> classify -> intake -> case -> skeptic -> liaison -> the Exchange (code) -> agencies, or Local Authorities first
                       contact <- whenever something is missing, if the tipper may be texted. The answer starts the tip again
                       cameras (Face Match) <- between intake and case, when there is a street address
        \______________ each arrow is one saved change in Cosmos DB ______________/

recording -> api -> transcriber -> api, and then as above
```

## How agents hand on work

Every item has a field `next`, with the name of the agent whose turn it is.

1. The agent hears from the change feed that something changed, and looks for items with its own name. Every 15 seconds it looks anyway.
2. It claims one for 100 seconds. If two try, Cosmos DB refuses one, because the document has changed since it was read.
3. It asks its model, then saves the answer and the next name in one write. That change wakes the next agent.

An agent that dies leaves its claim behind, and the step starts again when the claim runs out. So a model may be paid twice, but an answer is saved once and a message appears once. An agent that is told to stop gives its item back at once.

If a model fails or refuses, there is one retry, then another model, then a person. A refused danger check is an alert. An agent that got no answer tries again after 20, 60, and 180 seconds, while the tip is in the queue already.

A step can also wait: when Contact has asked for an address, the case agent starts by itself after three minutes without an answer.

Classification is the exception: if it gives no answer, the rules' mark stands, an officer is told, and the item goes on to intake.

## Run it

```bash
docker compose up --build      # from the top folder. Nothing is saved, and the models are stand-ins
curl -X POST localhost:8080/api/items -H 'content-type: application/json' -d '{"channel":"web","text":"I saw Ray Colter at the truck stop.","caseHint":"DN-401"}'
curl -N localhost:8080/api/events -H 'last-event-id: 0'
curl localhost:8080/api/reviews
```

## What's here

| File | Job |
|---|---|
| `dragnet/app.py` | The routes. Also marks and routes each item, in code |
| `dragnet/__main__.py` | Starts one agent: `python -m dragnet intake` |
| `dragnet/agents.py` | What each agent asks its model, and what code does with the answer |
| `dragnet/worker.py` | Claims, retries, and handing on |
| `dragnet/prompts.py` | What the case agent, the skeptic, the liaison, and Contact are told, and the checks in code on their answers |
| `dragnet/review.py` | What happens when an agent is stuck: new tries, the queue for a person, and what the agents learn from it |
| `dragnet/texting.py` | Follow-up questions: when one may be asked, links, addresses, and answers |
| `dragnet/cameras.py` | Face Match's simulated cameras: which still they show, and what is said about the score |
| `dragnet/abroad.py` | Does a tip name a place outside the USA? Only for the CIA |
| `dragnet/logs.py` | Reads Log Analytics for the System logs page |
| `dragnet/llm.py` | The only place that calls a model |
| `dragnet/store.py` | What is kept, and the rules for changing it |
| `dragnet/db.py` | Cosmos DB, and a stand-in in memory for tests |
| `dragnet/audio.py`, `measure.py` | What a recording really is and how long, and how many one sender may send |
| `dragnet/tracing.py` | One trace for each item, across all containers |
| `dragnet/cases.json` | The twenty. Only fills an empty database, once. To change a case after that, change it in Cosmos DB |
| `dragnet/names.py` | Finds a name that is spelled the way it sounds |
| `dragnet/people.py` | The cases, new people, who is in custody, and the automatic arrest |
| `dragnet/images.py` | Stores finished drawings: `python -m dragnet.images 21 face.jpg arrest.jpg` |
| `dragnet/exchange.py` | Decides who may be told, queues what a person has to see, and tells nobody twice |
| `dragnet/rules/` | The rules from `frontend/rules/`, in Python |

## Settings

| Variable | |
|---|---|
| `COSMOS_URL` | Needed, unless `LOCAL=true` |
| `AI_ENDPOINT` | The models. Without it, stand-ins answer |
| `OFFICER_PASSCODE` | Needed to delete everything, and for nothing else. A secret |
| `APPLICATIONINSIGHTS_CONNECTION_STRING` | Where traces go. Without it there are none |
| `AZURE_CLIENT_ID` | Which identity to use, in Azure. There are no keys |
| `IMAGES_URL` | For the API and Face Match: where drawings, known good photos (`<number>/face.jpg`) and camera stills (`<number>/still.jpg`, from `tools/faces/stills.py`) are, such as `https://….blob.core.windows.net/subjects`. Without it none are shown |
| `RECORDINGS_URL` | Where recordings are kept, such as `https://….blob.core.windows.net/recordings`. Without it `POST /api/recordings` answers `503` |
| `LOGS_WORKSPACE` | The Log Analytics workspace for the System logs page. Without it `GET /api/logs` answers `503`, or on one machine shows what this process writes |
| `DAILY_RECORDINGS` | How many recordings a day are taken. 50 unless set |
| `CORS_ORIGINS` | Websites that may call the API, with commas between |
| `DAILY_ITEMS` | How many items a day may go to the models. 200 unless set |
| `LOCAL` | `true` runs without Cosmos DB and saves nothing |

## Azure

Everything is in [`infra/`](../infra/), in East US 2. How a merge gets there, what each part is for, and what to do when it fails: [docs/DEPLOYMENT.md](../docs/DEPLOYMENT.md).

```bash
bash infra/setup.sh       # once. Shows what it will create and what that costs, and asks first
bash infra/demo.sh on     # and off, when you are done. Off, the agents cost nothing. The API is always on, for about 6 to 20 dollars a month
az containerapp logs show -g dragnet -n dragnet-intake --follow
az containerapp secret show -g dragnet -n dragnet-api --secret-name officer-passcode --query value -o tsv
```

Copy the values that `setup.sh` prints into the repo's settings on GitHub. From then on, every push to `main` that passes the tests is deployed. The demo stays on or off, as it was.

**Voice is switched on** by the variable `VOICE` with the value `true` in the repo's settings on GitHub. It costs about 0.006 dollars a minute of sound, at most about 0.60 a day, and one more container while the demo is on. To switch it off, delete the variable, deploy, and delete the app `dragnet-transcriber`. In a new resource group, run `infra/setup.sh` first.

**The System logs page** reads Log Analytics. The API has to be allowed to, once, by the owner of the subscription. `infra/setup.sh` does it for a new resource group. In one that exists, run this in Cloud Shell. It costs nothing, and takes a few minutes to work:

```bash
az role assignment create --role "Log Analytics Reader" --assignee-principal-type ServicePrincipal \
  --assignee-object-id "$(az identity show -g dragnet -n dragnet-app --query principalId -o tsv)" \
  --scope "$(az monitor log-analytics workspace show -g dragnet -n dragnet-logs --query id -o tsv)"
```

Anyone with the link can open that page, as nobody signs in. `backend/dragnet/logs.py` takes out addresses, keys, and Azure's numbers first. So never write a tip's words, a contact, or a secret to a log.

**To delete everything**, for good: tips, recordings, messages, releases, decisions, new people, and arrests. The twenty stay. No page can do this.

```bash
curl -X DELETE "$API/api/data" -H "Authorization: Bearer $PASSCODE" -H "Content-Type: application/json" -d '{"confirm":"delete everything"}'
```

To start over without deleting, press **Reset** in the control center, or call `POST /api/reset` with the passcode in the same header.

## What's missing

- The job that draws new people. They stay silhouettes until someone runs `tools/faces/` and stores the result.
- The agents only know the twenty. A tip about a new person isn't matched to that person's case.
- Real text messages, and real cameras. Both are simulated on purpose.
- Foreign police. By the owner's choice, a place abroad is treated like one at home.
- Files, such as scans. Text and recordings can be sent.
- A limit per sender that all copies of the API share. Each copy counts for itself, and a script with many addresses gets past it. The daily limits hold for everyone.
- Agencies share one database. In a real system each would have its own.
