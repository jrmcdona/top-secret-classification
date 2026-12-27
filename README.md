# Dragnet

**Top secret classification.** 
A simulated national manhunt network, built to look like a dark thriller and to run like a production system. Tips arrive by email, document, web, and phone. Eight AI agents work on them. Rules in code decide who is told, and people step in when it matters.

**See it:** https://jrmcdona.github.io/top-secret-classification/

**Everything here is fiction.** The people, faces, cases, and phone numbers are invented, and no real agency is involved.

| | |
|---|---|
| [Requirements](docs/REQUIREMENTS.md) | The scenarios and what the system must do |
| [Architecture](docs/ARCHITECTURE.md) | Parts, routing, agents, data, failures |
| [Deployment](docs/DEPLOYMENT.md) | What happens after a merge, what is in Azure, what it costs, and how to go back |
| [Evals](docs/EVALS.md) | How we measure it, and today's scores |
| [Control center](frontend/index.html) | The whole site: tips cross the network between the CIA, FBI, and police. The most wanted and every way to send a tip open over it |

## Status

| Part | State |
|---|---|
| **Live** | Works. The page plays what the back end really does, one tip at a time |
| **Demo** | Works without a back end. The cases are scripted. The rules it follows are real code |
| Classification, routing, sharing, and Sentinel rules | Work, with evals. Danger detection and classification need a model |
| API | Works on Cosmos DB: 19 routes and 2 health checks, with at least 20 evals for each of the 19 |
| Agents | All eight work, each in its own container |
| Simulated on purpose | The tipper's phone and the cameras. Nothing is texted, and no camera is used. The face comparison is real, on our own 3D renders |

## The agents

| Agent | Job | Model |
|---|---|---|
| Transcriber | Turns a recording into words | gpt-4o-transcribe-diarize |
| Classification | Judges how secret a tip is. Can raise the mark, never lower it | GPT-6 Luna |
| Fact Finder (`intake`) | Takes out the facts, with exact quotes, and says who it is about | GPT-6 Luna |
| Face Match (`cameras`) | Compares the known good photo with a still from a simulated camera, and gives a score | GPT-6 Luna |
| Case agent | Compares them with the person's file: act, watch, or discard | GPT-6.1 Sol |
| Skeptic | Looks for what is wrong with that | gpt-oss-120b |
| Liaison | Picks which agencies to alert, and writes the report | GPT-6.1 Sol |
| Contact | Texts the tipper when something is missing | GPT-6 Luna |

The Router, the sharing rules, Sentinel, and the automatic arrest are code. Grok 4.7 and text-embedding-3-small are deployed too, and nothing uses them yet.

## Show it to someone

1. Open the site on a computer, press **Live**, and click the fingerprint. The agents have to be on: `bash infra/demo.sh on`.
2. Open **Most wanted**, and pick someone who isn't in custody.
3. At the bottom of their details, open **Secret: a tip that leads to arrest**. Press **Use this tip**, then **Send it**. The address is copied.
4. When the phone asks for the address, paste it, and press **Send**.
5. The cameras look for a match, and the case agent and the skeptic decide. If they agree, there is an arrest.

The models really decide, so it can end in a case folder instead. **Reset** clears the room for everyone, and sets all twenty loose.

## Run it

```bash
npm start                    # the site, at http://localhost:8000
docker compose up --build    # the API and the agents with stand-in models, at http://localhost:8080
npm run evals
```

## Layout

```text
frontend/      the site: index.html is all of it. ops.html only forwards old links
  rules/       classification, routing, sharing, Sentinel. Runs in the browser and in the evals
  room/        the control center: globe, live room, phone, cameras, case folder, arrest film, and the demo tips
  assets/      portraits
backend/       the API and the agents, in Python. Each runs in a container
infra/         sets up Azure and deploys to it
contracts/     what both sides must agree on: the API, the records, and golden answers
evals/         labeled cases and scoring
docs/          requirements, architecture, evals, a picture of the workflow, and older prompts
tools/faces/   renders the portraits
```

The rules exist in JavaScript and in Python. `contracts/golden/` holds inputs with their right answers. Both versions must match every line, so they can't drift apart.

## Publish the site

**The site and the back end.** The API is at `https://dragnet-api.delightfulmoss-e75531a1.eastus2.azurecontainerapps.io`, and its address is in `frontend/config.js`. Nobody signs in, so anyone with the link can use Live: read tips, play recordings, approve releases, make arrests, and reset. Send only invented people, and nothing private. With no address, or when the API doesn't answer, the pages run on their own and play the demo. The API is always awake. The agents only work while the demo is on: `bash infra/demo.sh on`, then `off`.

To try both on one machine, run `docker compose up --build` and `npm start`, then open http://localhost:8000 and press **Live**.

In the repo's settings, under Pages, set the source to **GitHub Actions**. Each push to `main` that changes `frontend/` then publishes it at https://jrmcdona.github.io/top-secret-classification/. The back end is deployed to Azure by itself as well: see [Deployment](docs/DEPLOYMENT.md).

## Credits

Made with AI (Claude). The faces are 3D renders of people who don't exist, built from the public domain [MakeHuman](https://github.com/makehumancommunity/makehuman) base model.

Cities on the map come from [GeoNames](https://www.geonames.org/), under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
