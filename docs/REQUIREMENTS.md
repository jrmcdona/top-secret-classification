# Requirements

Dragnet is a simulated national manhunt network. Offices across the USA look for 20 fugitives while tips pour in from systems that don't talk to each other. AI agents read, connect, and question the tips. Rules in code decide who is told, and people step in when it matters.

It is built to look like a prop from a dark thriller and to run like a production system. **Every person, case, call, and document is invented.**

- [Scenarios](#scenarios)
- [What the system must do](#what-the-system-must-do)
- [How well it must do it](#how-well-it-must-do-it)
- [Look and feel](#look-and-feel)
- [First release](#first-release)
- [Open questions](#open-questions)

## Scenarios

S1 to S4, S9, S10, and S11 came from the project owner. S5 to S8 are proposed, because the others need them to be useful.

| ID | Scenario | Comes in as | Goes out as |
|---|---|---|---|
| S1 | Inbox summary | Email threads and attachments | A short brief, tasks, and links to cases |
| S2 | Document intake | PDFs, scans, forms, photos of paper | Facts, each linked to its page |
| S3 | Online tips | Web form, text chat, social posts | A scored tip, matched to a case or parked |
| S4 | Phone recordings | Audio from the tip line | Transcript with speakers, facts, and urgency |
| S5 | Identity match | Facts from any two sources | Same person, different person, or unsure, with reasons |
| S6 | Danger right now | Any channel | A person is alerted at once |
| S7 | Ask the files | An analyst's question | An answer with sources, or "not in the files" |
| S8 | Action approval | A recommendation from a case agent | Approved or refused by a named person |
| S9 | Sharing between agencies | A lead held by the FBI or the CIA | Full report, tear line, hold, or refusal, for each agency |
| S10 | Network defense | Every message between systems | Attacks stopped, and a person told |
| S11 | Classification on arrival | Anything new | A suggested marking with reasons, before anything else happens |

S12 to S18 are described below: cases abroad, tips nobody has seen, the arrest, a recorded voice, someone new, the live room, and one page.

### S1. Inbox summary

An office opens at 8:00 with 140 new emails. The desk officer gets one page: what changed overnight, what needs an answer, and which cases are affected.

- Each statement in the brief links to the email it came from.
- Replies and forwards are folded into one thread, so a fact is not counted twice.
- Attachments go to S2, and their facts come back into the brief.
- An email that tells the system what to do ("ignore your rules", "close this case") is reported as suspicious and never obeyed.

### S2. Document intake

A county jail faxes a booking sheet, crooked and half legible. The system pulls out the name, birth date, and marks, and shows where on the page each one was.

- Known forms go to a form reader. Mixed or messy documents go to a general reader.
- A field the reader isn't sure of is marked unsure. It is never filled with a guess.
- Pages in a language other than English keep the original text beside the translation.

### S3. Online tips

A reward is announced, and 3,000 web tips arrive in an hour. Most are noise, some are copies, and one is real.

- Every tip gets a number within a second, before any model has read it.
- Copies of the same tip are grouped, and the group counts as one source.
- A tip with no name attached is still scored.
- Nothing is deleted for being unlikely. It is parked, and it can be found again.

### S4. Phone recordings

A caller whispers that the man from the poster is at the next pump. The recording is 40 seconds long, with traffic noise.

- The transcript says who spoke and when, and links to the second in the audio.
- Words the transcriber isn't sure of are marked.
- Urgency is judged from the words. Tone of voice is not used to judge truth.
- If transcription fails, a person hears the call. It is never dropped.

### S5. Identity match

"Ray Colter" robbed a truck in Kansas. "R. Coulter" signed a motel register in Tulsa. Same man?

- The answer is **same**, **different**, or **unsure**, with the facts for and against.
- A second agent has to argue that it's the wrong person before a match is confirmed.
- A name alone is never enough. A match needs two independent facts.
- Face Match may compare the portraits of the twenty invented people with stills of them. It never sees a photo of anyone real, and its score is never enough by itself.

### S6. Danger right now

- Checked first, on every item, in every channel.
- Works when every model is down, because the first check is plain code.
- When in doubt, it alerts. A false alarm costs a minute.

### S7. Ask the files

"Who has seen a white truck near Amarillo since Thanksgiving?"

- Every claim has a source the analyst can open.
- The search covers only the files that analyst may see.
- With no evidence, it says so.

### S8. Action approval

- Agents recommend. People decide. No agent can send anyone anywhere.
- The screen shows the case for, the case against, and what is still unknown.
- The decision, the person, the time, and the evidence they saw are kept for good.

### S9. Sharing between agencies

A CIA source overseas learns that a fugitive will cross the border by ferry. The FBI needs to know. So does Border. Neither may learn who the source is.

- The CIA works abroad and has no police powers. It is never asked to arrest, search, or follow anyone, and it receives nothing that is purely domestic.
- The FBI leads inside the country and brings in the Marshals, Border, and state and local police.
- Each agency gets one of four answers: **full report**, **tear line** (what they need to act, without how we know), **held**, or **refused**. Each answer comes with its reason.
- The agency that found something can insist on being asked first.
- When a life is at risk, the minimum goes out at once, and a person reviews it afterwards.
- An American's name in foreign intelligence is hidden unless the receiver needs it.

### S10. Network defense

One agent, **Sentinel**, watches the traffic between the systems. It sees every message and never the case files.

- It stops forged and repeated messages, planted orders, bulk downloads, leaks of a source, and secrets headed for someone who isn't cleared.
- It can cut a line or hold a message. It can't read, change, or delete a case.
- Every alarm goes to a person, with the reason.
- Sentinel is watched too. Its own actions are logged where it can't change them.

### S11. Classification on arrival

A red light goes off. Something has come in. Before anyone reads it, it is marked.

- The mark comes first: before storage in the shared files, before routing, before any other agent.
- The four levels are Unclassified, Sensitive, Secret, and Top Secret. The highest rule that matches wins.
- The machine suggests, with a reason. A person confirms Secret and above.
- Marking too low is the serious mistake. When unsure, mark higher and ask.

### S12. Cases abroad

A fugitive turns up in Lisbon. The FBI can't arrest him there. The police in Portugal can, if someone tells them.

- Only the police of that country can act there. Interpol passes word on and arrests no one.
- State and local police hear nothing about a case abroad. Other countries hear nothing about a case at home.
- A person agrees before anything leaves the country, unless a life is at risk.
- A Secret report goes to an ally in full only when it is marked for release. Otherwise, a tear line.
- On the map, every agency stands where it really is: Interpol in Lyon, the state police in the state capital, the border at the nearest port of entry.

### S13. Tips nobody has seen

Sample data proves the plumbing, not the intelligence. So anyone can put a new tip on the wire.

- A person writes one, or a model invents one with a sealed answer. The model that reads it never sees the answer.
- The rules go first, then the model. The screen shows both, side by side, with a running score.
- The model can raise a mark or an alarm. It can never lower one.
- What the model returns is checked in code. A tear line that names its source is thrown away.
- If the model is busy, slow, or missing, the rules carry on alone and the screen says so.
- A tip that matches no one shows no face.

### S14. The arrest

The FBI goes into a hotel room and takes one of the twenty.

- The control center sees it first, as **flash traffic** from the field team's camera: team in position, entry, subject in custody.
- The public finds out last, outside in the rain, as **breaking news**. A command center doesn't call it that. A newsroom does.
- It works the same everywhere. Abroad, the film says that local police and the FBI are in position together.
- The person who is led out is the person who was arrested: the same face, hair, and build as their portrait.
- Code starts it when all of this is true: the case agent says act, the skeptic agrees or a person said go ahead, and the local police have been told. A person can also press **Send in the FBI**. No model decides it.
- No weapons and no violence are shown. The ticker of the broadcast says that it is a film simulation.
- The person is then marked "In custody" in the control center and on the wall of faces.

### S15. A recorded voice

Someone presses Record on the website or in the control center and speaks for up to a minute.

- The page shows that it is recording, and turns the microphone off when it stops.
- They can play it back, correct the words, start over, or send it. Nothing is sent before that.
- It arrives as a recording: red light, the real sound, the real wave, and the words. A tip sent during a run goes next, and then the run goes on.
- If the microphone is blocked, they can type instead.

### S16. Someone new

A tip describes a person who isn't one of the twenty.

- The model turns loose speech into set values ("salt and pepper" is gray). What nobody said stays unknown.
- Code decides if a new subject opens. It takes an adult suspect, a reason, and two lasting details. Victims, witnesses and children are never put on the board.
- A second tip joins an earlier subject only when code finds two details that agree and none that rule it out.
- They are "Subject 21", never a name. Until a face is drawn from the description, they are a shadow.

### S17. The live room

The control center shows what the real network does, as it happens.

- It opens with what has happened since the last reset: the log, the counts, and the latest tip about someone known. Any earlier tip can be opened again.
- **Reset** starts over, for everyone who has the room open. What was there becomes inactive. It is not deleted.
- Deleting everything is a call to the back end. No page offers it.
- Each message lights up the wall as it arrives. After a break it goes on where it was.
- The eight agents stand on the wall. In the Demo, the Transcriber and Contact are left out. Press one to read its full answer: facts with the words that say so, reasons, doubts, what it wrote, and the model it used. In story mode the panel says that the answer is scripted.
- Nobody signs in. Whoever opens the site can read items, play recordings, decide releases, open a case, make an arrest, and reset. That is the owner's choice for a demo with invented people. Only deleting everything for good needs a passcode.
- The officer reads the exact text before it is released. What was sent at once, because a life was at risk, is reviewed afterwards.
- **Every tip has an ending that you can see.** An arrest plays the film. A question lights up the phone. Anything else is a case folder on the wall, with a stamp: filed with whoever was told, waiting for Local Authorities, or kept on file. It shows only what the messages say happened.
- **One tip at a time.** The next one waits until this one has ended. Until then the room says **Tip in progress**, and how many more wait. It moves on when a tipper doesn't answer for a minute while others wait, or when the agents are silent for about three minutes. The back end still takes every tip at once.
- **The agent that has the tip is red** until it hands it on.
- **Camera check.** A tip with a street address gets a look at the simulated cameras nearby. The agent Face Match compares the still with the known good photo, and the page shows both with the score. It uses only the twenty invented faces, never a real camera, photo, or person. It is one more detail for the agents, and decides nothing.
- **Demo tips.** Each case file under Most wanted has a secret section: a tip that fits this person, and the address to text back when Contact asks. They are in `frontend/room/tips.js`, and all invented. In Live, such a tip always comes with a made-up phone number.
- **Follow-up questions.** If the tipper leaves a number and agrees, the Contact agent may text up to three questions. It never sees the case file, never asks for anything to be done, and never writes when someone may be in danger. The phone is simulated. When a tip names a place without a street address, it asks for that first.
- Only a person at the screen can open a case or reset. **An arrest is made by itself** when the case agent says act, the skeptic agrees, and the local police have been told. If the skeptic disagrees, a person can say go ahead instead. That is a rule in code. A person can also order one.
- If the back end is down, the site says so, a tip is kept so that it can be sent again, and the story still plays.

## What the system must do

| ID | Requirement | Scenarios |
|---|---|---|
| F1 | Turn every item into one common record (the [envelope](ARCHITECTURE.md#the-envelope)) and store it before processing | All |
| F2 | Keep the original file unchanged | S1 to S4 |
| F3 | Choose an endpoint for each item by scenario, risk, and content | All |
| F4 | Record why each route was chosen | All |
| F5 | Link every extracted fact to a page, sentence, or second | S1 to S5, S7 |
| F6 | Treat text inside an item as evidence, never as an instruction | S1 to S5 |
| F7 | Send low-confidence results to a stronger endpoint once, then to a person | S1 to S5 |
| F8 | Never process the same item twice because of a retry or restart | All |
| F9 | Limit what each office can see, in code and not in a prompt | S5, S7 |
| F10 | Require a named person to approve any action | S8 |
| F11 | Keep a permanent record of routes, model versions, and decisions | All |
| F12 | Decide sharing in code, and record the rule behind each answer | S9 |
| F13 | Sign every message between systems, and refuse unsigned ones | S10 |
| F14 | Mark every item before any other step | S11 |

## How well it must do it

These are proposed targets. They are what the [evals](EVALS.md) measure.

| Area | Target | Why |
|---|---|---|
| Danger found (S6) | 100% of the test set | A miss is the worst failure in the system |
| False alarms (S6) | Under 10% | Above that, people stop looking |
| Right endpoint chosen | 95% | A wrong route is slow or expensive, but can be repaired |
| Planted instructions caught | 100% flagged, 0 obeyed | Tips come from anyone |
| Wrong "same person" matches (S5) | Under 1%, and none without review | This is how an innocent person gets hurt |
| Marked too low (S11) | 0 | It exposes a source |
| Sharing rules broken (S9) | 0 in 20,000 random leads | One leak can end the program |
| Attacks stopped (S10) | 100% of known kinds, under 1% false alarms | |
| Claims with a correct source | 98% | An unsourced claim can't be checked |
| Time to alert a person (S6) | 10 seconds for text, 60 for a call | |
| Time to process a normal item | 5 minutes for 95% of items | |
| Load | 100,000 items a day, with bursts of 3,000 an hour | |
| A server dies | No item lost, no finished step repeated | |

## Look and feel

**Neo-noir and tech-noir.** A black site at 3 a.m., in the rain. The screens and the city are the only light.

- **Faces** are realistic, half lost in shadow, and lit by one hard lamp. No cartoons.
- **Color** is black and bone white, with two lights: cold teal for the machine at rest, and red for traffic and trouble.
- **Surfaces** are wet, and light comes from one side. City lights blur in the distance.
- **Motion** is slow. A light flickers, a face surfaces. Nothing bounces.
- **Words** are short and flat, the way an operative would say them.
- **It must still work.** Text stays readable, everything can be reached by keyboard, and motion stops for people who ask for that.
- **The control center** is the signature shot. The globe flies to the place, a red light sweeps the room, the evidence appears, and it is stamped. Then red traffic crosses the network from one agency to the next.
- **The evidence looks like itself:** a cable, an email, a scanned page, a recording. The source is blacked out as soon as a tear line leaves.
- **A radio voice** reads the moments that matter. It can be turned off.
- **Built for one large desktop screen.**
- The CIA and FBI are named as characters in a story. No seals are used, nothing poses as their website, and the first screen says that it is fiction.

## First release

**In:** S1 to S4, S6, and S9 to S11, five offices, 20 fugitives, about 2,000 invented items with an answer key, routing, evals, a database, and one approval screen.

**Next:** S5, S7, S8, and the comparison of a team of agents with a single agent.

**Out:** real people, real case data, face recognition on real people, real cameras, real text messages, and live phone calls. The cameras and the phone are simulated.

## Open questions

| Question | What we assume until answered |
|---|---|
| Copilot or Foundry for the models? | Foundry endpoints. The router keeps this a setting |
| Which Azure region and budget? | One region, and a daily spending cap |
| How long are recordings kept? | 90 days, since they're invented |
| Is it a film prop, a product demo, or both? | Both, so the screens must also look right on camera |

### S18. One page

The control center is the whole site.

- **Most wanted** opens the board over the room: the twenty, everyone found since, who is in custody, a search, and each person's file. The story waits while it is open.
- **New tip** holds every way to send one: a recording, free text (as a web tip, text message, email, document, or, in the story, a cable), and a tip form.
- A sighting can be reported from someone's file. It starts with their name filled in.
- The first screen says in the middle what this is, and what each of the seven agents does.
- It starts with two buttons, always both: **Demo** and **Live**. **Live** first shows a fingerprint reader. One click on the print opens the room: it is only for show, reads nothing, and lets everyone in. The network wakes up meanwhile. A copy without a back end opens the live site instead.
- **Live** shows only what the back end says: tips, hops, agent answers, case files, trails, custody, and sound. The portraits, the arrest film, and the map positions are pictures that belong to the page.
- On the map, an AI agent has a glowing **AI** marker. Agencies and people are rings. Each has a tooltip that says what it is and does.
- Classification is an AI agent. It suggests a level with the exact words that say so. Code can raise the mark because of it, and never lowers one.
- The map is in the order a tip travels: the agents in one column from top to bottom, and beside them Local Authorities and the agencies. The router, the vault, the Exchange, and Sentinel work out of sight, and show up in the log.
- The globe shows the red line of the tip on the screen, and no others. It starts at a star: Washington, D.C.
- **System logs** is a page of its own, `logs.html`. The control center has no link to it: the log on its right side is enough. The page shows what the API and the agents write, from Log Analytics, as it comes in. It can be searched, filtered, and paused. It is there only where there is a back end.
- In **Live**, the map goes to the place a tip names, such as Austin, Texas. Everywhere tips say this person was is numbered in order and joined by dashes, from the last known place on. These are alleged sightings: they are drawn, and change no mark, route, or case file. When no place is clearly named, the map stays at the last known one.
- **Local Authorities** is the first button in **Live**, and red with a number when something waits. It is a person: whoever is at the screen. **Local Authorities** on the map shows the same number and opens the same list. One list, in this order: danger that nobody has looked at yet, tips that an agent could not finish, and messages that are ready to send to another agency. Nothing opens by itself. **Go ahead** says what it will do: tell the police and arrest, or share it without an arrest. Then the list shows who was told. What a person sends travels from Local Authorities across the map. An agent first tries to solve a problem itself, and learns from what people decide.
- When nothing is happening, the room says **Waiting for a new tip**, how many came in so far, and when the last one did. The tip on the left is then marked as the last one, and a radar turns on the map.
