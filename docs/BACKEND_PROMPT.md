# Prompt for the back-end session

> **Out of date.** The back end was started in Python with Supabase, not .NET and Cosmos DB. See [backend/README.md](../backend/README.md) for what exists. The rules and tests below still say what it must do.

Start a new session with this repo attached, and paste everything below the line.

---

Build the first working slice of the back end for Dragnet, in `backend/` of `jrmcdona/top-secret-classification`.

**Read first:** `CLAUDE.md`, `docs/REQUIREMENTS.md`, `docs/ARCHITECTURE.md`, `docs/EVALS.md`, and everything in `contracts/`. The front end is finished enough to use. Look at `frontend/ops.html` and `frontend/rules/` to see the behavior you are making real.

**What it is:** a fictional national manhunt network. Emails, documents, web leads, and phone recordings arrive. Each one is classified at once, routed to the right endpoint, read by AI agents, and shared between the CIA, the FBI, and state and local police by strict rules. A cyber security agent called Sentinel watches the traffic. All data is invented.

**This session: one online lead (S3), end to end, running on my machine.**

1. `POST /api/items` stores the lead in Cosmos DB and answers with a number. It calls no model.
2. The change feed starts a durable workflow: classify, route, read, decide who may know, wait for a release officer if needed, deliver.
3. `GET /api/events` streams each step, so `frontend/ops.html` can show real traffic. Add a live mode to that page, and keep the simulation as the default.
4. `GET` and `POST /api/releases` let a person approve or refuse.

**Use:** .NET 10, Cosmos DB for NoSQL, the Durable Task SDK, and OpenTelemetry. Start everything with one command, using the local emulators for Cosmos DB and Durable Task. Check the current Microsoft documentation before choosing packages or versions, because these change often.

**Models:** put them behind one interface with two versions: a fake that always gives the same answer, for tests, and Microsoft Foundry. I may not have a Foundry endpoint yet, so everything must run on the fake. Never write a key into a file.

**Rules that must hold**
- Port classification, routing, sharing, and Sentinel to C#. They must match every line in `contracts/golden/`. If a rule looks wrong, tell me. Don't change the golden files to make a test pass.
- Every step can safely run twice. A finished step is never repeated, and nothing is delivered twice.
- Agents that read raw items have no tools and return only fields from a fixed schema.
- Only the Exchange can read more than one agency's data.
- Danger reaches the duty officer even when every model is down.

**Prove it with tests**
- The golden files, in C#.
- Kill the worker in the middle of a workflow. It finishes after a restart, with no finished step repeated.
- Freeze the model. The step times out, moves up one endpoint, then goes to a person.
- Turn the models off. A dangerous lead still raises an alert.
- Send 3,000 leads in a burst. None is lost, and urgent ones go first.
- Send the same lead 400 times. It counts as one source.

**Not now:** real Azure deployment, phone recordings, documents, inbox briefs, case agents, sign-in beyond a stub. Don't create Azure resources or anything that costs money without asking me.

**How to work:** start with a short plan and the project layout, then build. Ask me only about decisions I would regret. Commit in small steps on a branch and open a pull request. At the end, show me one lead crossing the network, the test results as they are, and what is still fake.
