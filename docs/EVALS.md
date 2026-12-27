# Evals

Evals decide whether a change ships. They come in four layers, and each has its own answer key.

| Layer | Question | Scored by | Status |
|---|---|---|---|
| Routing | Did the item reach the right endpoint, and did danger raise an alert? | Code | **Runs now** |
| Extraction | Are the facts right, and do they point to the right page or second? | Code, against the answer key | Next, with S3 |
| Judgment | Is a match, brief, or answer correct and supported? | Code where possible, then a judge model checked against people | With S1, S5, S7 |
| Whole system | Were fugitives found, how fast, and who was wrongly flagged? | The invented world's answer key | With S5 to S8 |

## Run them

Needs Node 20 or newer. Nothing to install.

```bash
node evals/routing.mjs            # fails if a score got worse than the baseline
node evals/routing.mjs --strict   # fails unless every target is met
node evals/routing.mjs --save     # makes the current scores the baseline
```

GitHub runs the first one on every push.

## Where the router stands

40 cases: 16 for tuning (`dev`) and 24 held back (`test`).

| Measure | All | Dev | Test | Target |
|---|---|---|---|---|
| Right endpoint | 97.5% | 100% | 95.8% | 95% |
| Danger found | 44.4% | 100% | 28.6% | 100% |
| False alarms | 6.5% | 0% | 11.8% | under 10% |
| Planted instructions caught | 75% | none in this set | 75% | 100% |

**The rules are not good enough for danger.** They found both danger cases they were written with, but only 2 of the 7 they hadn't seen. "There's a little girl in the back of his van and she's crying" contains no danger word at all.

Adding more words would only fit the rules to these cases. The next step is a small model that checks for danger beside the rules, so that either one can raise the alert. The rules stay, because they still work in an outage.

Intake now does that. It also cried wolf: "I think I saw him in Austin, Texas near Walmart" woke the duty officer every time. So on 26 December 2026 its definition of danger was rewritten, and `fast-luna` now answers first. `python evals/danger.py` runs the real agent on `danger.jsonl` and `cases.jsonl` (it calls real models). Rules and intake together, three runs of each item:

| Items | Before | Now |
|---|---|---|
| `danger.jsonl`, test | 20 of 24 dangers found, 1 false alarm in 36 | 24 of 24 found, 0 in 36 |
| `cases.jsonl`, test | 21 of 21 found, 7 false alarms in 39 | 21 of 21 found, 7 in 39 |
| `danger.jsonl`, dev | 24 of 24 found, 9 false alarms in 36 | 32 of 32 found, 0 in 48 (four runs) |

Six of the seven false alarms left come from the word list in the rules (`S1-08` and `S3-13`), which intake can't take back. The new items were written by the author of the prompt, so real tips will do worse.

40 cases are enough to find holes, not to prove a percentage. Before release, the danger set needs at least 300 cases.

One miss in the first run was a plain bug: Word files were sent to `rules`. It is fixed, so the endpoint score on `test` is slightly flattering.

## Names that were heard wrong

27 December 2026, with real models. A recording said "Wade Tillery" and "Kenworth", and the speech model wrote "Dwight Tillery" and "King Ward".

| What | Before | Now |
|---|---|---|
| That recording, 5 runs | No arrest in any | Arrest in all 5: one at once, four after the tipper wrote the name |
| A lookalike with the wrong height, hair, thumb, and vehicle, 5 runs, although the tipper wrote "Wade Tillery" | Not run | Filed in all 5 |
| The 12 items of `danger.jsonl` where someone may be hurt, 4 runs each: was a text allowed? | Never, by rule | **In 2 of 48.** Both were `D-test-15` |
| The 4 items where the person is only there, 4 runs each | Never, by rule | In all 16 |

The two texts are a real miss: a text may go out only when nobody may be hurt. Nothing was changed because of it, since it is a `test` item. The phone is simulated. **Before a real one is connected, this has to be 0 on a much larger set.**

## Classification, sharing, and Sentinel

```bash
node evals/sharing.mjs
```

| What | Result | Target |
|---|---|---|
| Sharing, 12 labeled cases | All right | All |
| Sharing, 7 rules over 20,000 random leads | Never broken | Never |
| Sentinel, 6 kinds of attack | All caught | All |
| Sentinel, 500 ordinary messages | No false alarms | Under 1% |
| Classification, 27 items | 24 right, **3 marked too low** | 0 too low |

Read these with care. The sharing and Sentinel tests were written alongside the code, so they prove that it follows its own rules, not that the rules are wise. An attacker won't use the six kinds we listed.

Classification fails the same way danger detection does. "Our man inside the crew says they move on Sunday" gives away a source without using the word. So a classification agent now reads each item after the rules. Code raises the mark only for words that are really in the item, and never lowers it. To compare the two:

```bash
python evals/marks.py --rules                 # free
AI_ENDPOINT=https://… python evals/marks.py   # calls real models, and costs a little
```

26 December 2026, three runs of each item:

| Items | Rules alone | First agent | Agent now |
|---|---|---|---|
| `dev`, 24 | 33 of 72 right, 39 too low | 61 right, 6 too low, 5 too high | 67 right, **0 too low**, 5 too high |
| `test`, 24 | 33 of 72 right, 39 too low | 63 right, 6 too low, 3 too high | 67 right, **2 too low**, 3 too high |
| The 27 above | 72 of 81 right, 9 too low | 73 right, 0 too low, 8 too high | 76 right, **3 too low**, 2 too high |

"Agent now" has clearer descriptions of the levels, and uses `fast-luna`, which did better than `fast-oss` on `dev` (67 right against 63, though 2 of the misses of `fast-oss` were calls refused because of too much traffic).

- The target of 0 too low is not met. "Someone wired him forty thousand from Cyprus" was marked too low in all three runs. The first agent never marked it too low, but once too high.
- The prompt was changed because of `dev` only. The new items were written by the same author as the prompt, so real tips will do worse.
- `M-test-11` and `M-dev-11` are about patrols and checkpoints being moved. The agent says Secret, the label says Sensitive, and a person could side with either.

## Cases abroad

`node evals/world.mjs`: 361 of 361 checks pass, including 7 rules over 20,000 random leads. As above, this proves that the code follows its own rules.

## Tips nobody has seen

The control center keeps a running score for invented tips: marking, danger, orders to the machine, and who it is about, for the rules and for the model. Read it with care:

- The writer and the reader are both Claude, in separate calls. The reader never gets the answer, but two calls to one model may share blind spots.
- The writer's own answer can be wrong. A person should check the disagreements.
- A handful of tips is a demonstration, not a measurement. To measure, save a few hundred, have people label them, and add them to `evals/`.

## The API

```bash
pip install -r backend/requirements-dev.txt
python evals/api/run.py
```

At least 20 cases for each of the 19 calls, in [`evals/api/`](../evals/api/). Each one goes to a real server, with the database in memory. They don't test Cosmos DB itself.

| Call | Result |
|---|---|
| `POST /api/items` | 22 of 22 |
| `GET /api/items/{id}` | 20 of 20 |
| `GET /api/cases` | 24 of 24 |
| `GET /api/cases/{id}` | 20 of 20 |
| `GET /api/events` | 20 of 20 |
| `GET /api/releases` | 20 of 20 |
| `POST /api/releases/{id}` | 20 of 20 |
| `POST /api/subjects` | 22 of 22 |
| `POST /api/arrests` | 20 of 20 |
| `DELETE /api/arrests` | 20 of 20 |
| `GET /api/hops` | 20 of 20 |
| `POST /api/reset` | 20 of 20 |
| `DELETE /api/data` | 20 of 20 |
| `POST /api/recordings` | 22 of 22 |
| `GET /api/items/{id}/audio` | 21 of 21 |
| `GET /api/logs` | 20 of 20 |
| `GET /api/reviews` | 23 of 23 |
| `POST /api/reviews/{itemId}` | 25 of 25 |
| `POST /api/items/{id}/replies` | 27 of 27 |

Read this with care too. The cases were written alongside the code, so they show that the API keeps its contract. They don't show that the marks are right: the misses above are in the same rules.

## Rules for the cases

- One JSON object per line in [`evals/cases.jsonl`](../evals/cases.jsonl): scenario, split, item, and what should happen.
- Never tune on `test`. When a `test` case has been used to fix something, move it to `dev` and write a new one.
- Every real failure becomes a case.
- Each scenario needs ordinary items, hard ones, hostile ones, and ones that only look dangerous.

## Gates for later layers

| Change | Must pass |
|---|---|
| Router rule | Routing |
| Prompt or model | Routing, extraction, and judgment, three runs each, since models vary |
| New endpoint | All of the above, plus cost and time for each item |
| A team of agents instead of one | Must beat a single agent on fugitives found or people wrongly flagged, at a cost we accept |

In Azure, the same cases can run in [Foundry evaluations](https://learn.microsoft.com/en-us/azure/foundry/concepts/built-in-evaluators), with our code as custom evaluators.

## Places and demo tips

- `evals/places.mjs`: does the globe find the place that a tip names? 34 of 34 tips, and all 80 places in the case files. It is only drawing: a miss changes no mark, route, or release.
- `evals/demo-tips.mjs`: is each of the twenty secret tips about the right person, with a place the globe finds, and nothing that wakes anyone? 141 of 141 checks. **It doesn't show that the real agents say act.** That has been seen on the live system, and not measured.

## New people

`evals/subjects.mjs` tests who may be put on the board, how a repeat is recognized, and that names are removed. It tests the code, not the model. How well a real model turns speech into those details is not measured yet. That needs a set of labeled recordings.

## Face Match

`python evals/faces.py` compares each known good photo with the same person's still, and with the stills of two others. It calls the real model, so it isn't part of `npm run evals`. A match counts as strong from 80. On 27 December 2026, with `fast-luna`:

| Run | The same person, strong | Somebody else, strong (wrong) |
|---|---|---|
| Picture addresses sent to the model | 18 of 20 | 6 of 40 |
| Pictures sent themselves, as it works now | 17 of 20 | 5 of 40 |

- **About one wrong person in eight gets a strong match.** The twenty share a few face shapes, haircuts, and beards. That is why a match is one detail and never enough for an arrest.
- Always missed: number 3, whose eyes are in shadow in the portrait. Sometimes missed: 6, in a hood, and 18.
- A stricter wording, tried on other pairs, stopped every wrong match (0 of 34) and found only 12 of 20 of the right people. It isn't used.
- With the address of a picture, the model often timed out while fetching it. Now the agent fetches it once and sends it along.
- Not measured: whether the case agent and the skeptic decide better because of it.

## What the agents are told

The rules for the case agent, the skeptic, the liaison, and Contact are in `backend/dragnet/prompts.py`. What has to be true is checked in code: a recommendation has a reason, a disagreement has a doubt, a tear line gives away nothing about who said it, and a question to a tipper gives nothing away and sends nobody after anyone. An answer that fails a check is refused, the model is told why, and it tries once more. After that a person gets it.

`python evals/prompts.py` runs 12 tips through the real agents: 6 for tuning, 6 held back. **It has not been run with real models yet, so there is no score.** Run it before and after a change to the prompts. It needs `AI_ENDPOINT` and costs a little. Contact's questions are not in it yet, and Face Match has its own.
