# Prompt for the front end

Pull main and make a new branch from it. Don't use control-center any more: all of it is in main. The back end is live in Azure. Test the site against it, fix what doesn't match, then open a PR into main. Merging to main puts the site and the back end live, once the checks pass.

Don't press Reset or call DELETE /api/data on the live system until the project's owner says so. The test data there is to stay.

## What's live

- The API address is already in frontend/config.js. contracts/API.md describes each route.
- These work in Azure: POST /api/items, GET /api/items/{id}, GET /api/cases and /api/cases/{id}, GET /api/hops, GET /api/events, GET /api/releases, POST /api/releases/{id}, POST /api/subjects, POST /api/arrests, DELETE /api/arrests.
- The API sleeps when nobody uses it, so the first call can take a while. Show that it is waking.
- Browsers may call it from https://jrmcdona.github.io and http://localhost:8000 only.
- config.js uses http://localhost:8080 on localhost. To test the live API from there, set window.DRAGNET_API before config.js loads, and don't commit that.

## New: voice

Read "Voice" in contracts/API.md. The back end is built and tested, but switched off in Azure until the project's owner approves the cost. There, POST /api/recordings answers 503 for now. Build against localhost, where it works with a stand-in instead of a speech model:

    docker compose up --build          # then open the site on http://localhost:8000

1. In live mode, send the recording from room/recorder.js to POST /api/recordings, with the corrected words as `draft`. Send no other field than `file`, `caseHint`, `contact` and `draft`.
2. If it answers 415, 429 or 503, send the words to POST /api/items instead, with the channel `phone`, and say that the sound was not sent. With no words, ask for them. Never drop a tip silently.
3. Add `transcriber` to the operations room, between the router and intake. The hops are listed in the contract.
4. For a signed-in person, show the transcript with its speakers and times, play the sound from GET /api/items/{id}/audio, and jump to a line when it is clicked.
5. While `held` is true, show the item as Secret and say that it is being transcribed. For `needs_listener`, show the draft, the player, and that a person has to listen.
6. Story mode stays as it is.

## The agents

- They are switched off between demos. A tip sent then is saved and stays at "routed" until they are on. Say that it is waiting, not that it failed.
- Ask the project's owner to switch them on when you need them. They cost money while they run.
- A recording sent while they are off stays at "transcribing". That is not a failure either.
- A tip takes about 20 to 30 seconds to go through all four.

## Please do

1. Test each page live: send a tip, watch the hops, sign in, read a release, open a subject, arrest, and set everyone loose.
2. room/subjects.js and room/incoming.js have comments saying the API doesn't exist yet. When there is a back end, use it for subjects and arrests, not the browser's own copy.
3. New people have null in most fields and stay a silhouette until images.status is "ready". Make sure no page breaks on that.
4. If the API is down, the story mode must still work.
5. Send golden answers for decideSubject, in contracts/golden/. The back end needs them to check a new suspect on the server.

## Rules

- The project's owner will give you the officer's passcode. Never put it in code, a URL, a commit or a log.
- Everything is fiction. No real people, voices or cases, even in tests.
- Subjects and arrests you create are real records, and subjects can't be deleted through the API. Create one or two, and list their codes in your report, so that the back end can remove them.
- Cables are not built yet. Leave them out of live mode.

Report what you tested, what failed, and what you need from the back end.
