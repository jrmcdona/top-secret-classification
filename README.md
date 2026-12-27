# Dragnet

**Top secret classification.** 
A simulated national manhunt network, built to look like a dark thriller and to run like a production system. Leads arrive by email, document, web, and phone. AI agents connect them. People decide.

**Everything here is fiction.** The people, faces, cases, and phone numbers are invented, and no real agency is involved.

| | |
|---|---|
| [Requirements](docs/REQUIREMENTS.md) | The eleven scenarios and what the system must do |
| [Architecture](docs/ARCHITECTURE.md) | Parts, routing, agents, data, failures |
| [Evals](docs/EVALS.md) | How we measure it, and today's scores |
| [Control center](frontend/index.html) | The whole site: leads cross the network between the CIA, FBI, and police. The most wanted and every way to send a signal open over it |

## Status

| Part | State |
|---|---|
| Website | Works. Tips stay in the browser |
| Control center | Works, worldwide. The sample cases are scripted. New signals are read live by a model when the page runs on claude.ai. The rules it follows are real code |
| Classification, routing, sharing, and Sentinel rules | Work, with evals. Danger detection and classification need a model |
| API | Works on Cosmos DB, with 20 evals for each route. Not yet connected to the website |
| Agents | Intake, case, skeptic, and liaison work, each in its own container. The others are a design |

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
  room/        the control center's globe, places, and evidence screen
  assets/      portraits
backend/       the API and the agents, in Python. Each runs in a container
infra/         sets up Azure and deploys to it
contracts/     what both sides must agree on: the API, the records, and golden answers
evals/         labeled cases and scoring
docs/          requirements, architecture, evals, and the prompt that starts the back end
tools/faces/   renders the portraits
```

The rules exist in JavaScript and in Python. `contracts/golden/` holds inputs with their right answers. Both versions must match every line, so they can't drift apart.

## Publish the site

**The site and the back end.** The API is at `https://dragnet-api.delightfulmoss-e75531a1.eastus2.azurecontainerapps.io`, and its address is in `frontend/config.js`. Nobody signs in, so anyone with the link can use Live: read tips, play recordings, approve releases, make arrests, and reset. Send only invented people, and nothing private. With no address, or when the API doesn't answer, the pages run on their own and play the demo. The API is always awake. The agents only work while the demo is on: `bash infra/demo.sh on`, then `off`.

To try both on one machine, run `docker compose up --build` and `npm start`, then open http://localhost:8000 and press **Live**.

In the repo's settings, under Pages, set the source to **GitHub Actions**. Each push to `main` then publishes `frontend/` at https://jrmcdona.github.io/top-secret-classification/.

## Credits

Made with AI (Claude). The faces are 3D renders of people who don't exist, built from the public domain [MakeHuman](https://github.com/makehumancommunity/makehuman) base model.

Cities on the map come from [GeoNames](https://www.geonames.org/), under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
