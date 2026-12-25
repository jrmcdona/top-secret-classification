# Dragnet

**Top secret classification.** 
A simulated national manhunt network, built to look like a dark thriller and to run like a production system. Leads arrive by email, document, web, and phone. AI agents connect them. People decide.

**Everything here is fiction.** The people, faces, cases, and phone numbers are invented, and no real agency is involved.

| | |
|---|---|
| [Requirements](docs/REQUIREMENTS.md) | The eleven scenarios and what the system must do |
| [Architecture](docs/ARCHITECTURE.md) | Parts, routing, agents, Cosmos DB, failures |
| [Evals](docs/EVALS.md) | How we measure it, and today's scores |
| [Control center](frontend/ops.html) | The live simulation: leads cross the network between the CIA, FBI, and police |
| [Website](frontend/index.html) | The most wanted, and three ways to send a tip |

## Status

| Part | State |
|---|---|
| Website | Works. Tips stay in the browser |
| Control center | Works, in the USA and worldwide. The sample cases are scripted. New signals are read live by a model when the page runs on claude.ai. The rules it follows are real code |
| Classification, routing, sharing, and Sentinel rules | Work, with evals. Danger detection and classification need a model |
| Azure, Cosmos DB, agents | Designed, not built |

## Run it

```bash
npm start         # the site, at http://localhost:8000
npm run evals
```

## Layout

```text
frontend/      the site: index.html (the twenty), ops.html (control center)
  rules/       classification, routing, sharing, Sentinel. Runs in the browser and in the evals
  room/        the control center's globe, places, and evidence screen
  assets/      portraits
backend/       .NET services on Azure. Not started
contracts/     what both sides must agree on: the API, the records, and golden answers
evals/         labeled cases and scoring
docs/          requirements, architecture, evals, and the prompt that starts the back end
tools/faces/   renders the portraits
```

The rules exist in JavaScript now, and will exist in C# too. `contracts/golden/` holds inputs with their right answers. Both versions must match every line, so they can't drift apart.

## Publish the site

In the repo's settings, under Pages, set the source to **GitHub Actions**. Each push to `main` then publishes `frontend/` at https://jrmcdona.github.io/top-secret-classification/.

## Credits

Made with AI (Claude). The faces are 3D renders of people who don't exist, built from the public domain [MakeHuman](https://github.com/makehumancommunity/makehuman) base model.
