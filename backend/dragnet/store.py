"""What is kept, and the rules for changing it. Works the same on Cosmos DB and in memory: see db.py."""
import contextlib
import asyncio
import hashlib
import json
import random
import secrets
import time
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from .db import Conflict
from .rules.policy import AGENCIES
from .rules.router import full_text, is_danger

# Only to fill an empty database, once. After that the cases in the database are the ones that count: see cases().
SEED = json.loads((Path(__file__).parent / "cases.json").read_text(encoding="utf-8"))
PEOPLE = "people"  # the partition of the cases, new people, and arrests
CASES_FRESH = 30  # seconds. Every tip needs the cases, and they hardly ever change
SOURCE = {"email": "inbox", "document": "docs", "phone": "calls", "web": "tips", "text": "tips", "social": "tips"}
ARRIVED = {"inbox": "New email", "docs": "New document", "calls": "New recording", "tips": "New tip", "stations": "A cable from overseas"}
FIRST = 10**16  # taken from the rank of anything urgent, so that it sorts before the rest
_SHOWN = ("id", "channel", "from", "office", "receivedAt", "mime", "subject", "text", "language", "form", "messages", "contentHash",
          "caseHint", "contact", "mark", "route", "caseId", "steps", "status")
_VOICE = ("seconds", "held", "draft", "transcript", "review", "followUp", "texting", "thread", "cameras")  # only a recording has the first four, only what needed a person the fifth, and only a tip that may be texted the rest
_RELEASE = ("id", "itemId", "caseId", "to", "verdict", "rule", "human", "level", "text", "masked", "createdAt")
_last = 0


def new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(12)}"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def tick() -> int:
    """Microseconds, and never the same number twice from one process."""
    global _last
    _last = max(_last + 1, time.time_ns() // 1000)
    return _last


def content_hash(subject: str | None, text: str | None) -> str:
    """The same words are the same tip, however they are spaced or capitalized."""
    words = " ".join(full_text(subject, text).casefold().split())
    return "sha256:" + hashlib.sha256(words.encode()).hexdigest()


async def cases(db) -> list[dict]:
    """The cases, from the database. A change made there shows within half a minute."""
    kept = getattr(db, "cases_kept", None)
    if kept and time.monotonic() - kept[0] < CASES_FRESH:
        return kept[1]
    rows = await db.find("cases", 1000, partition=PEOPLE)
    if not rows and await _seed(db):
        rows = await db.find("cases", 1000, partition=PEOPLE)
    found = [r["case"] for r in rows]
    if found:
        db.cases_kept = (time.monotonic(), found)
    return found


async def _seed(db) -> bool:
    """All in one write, with a note that it was done. So it happens once, and a case that someone deletes later stays deleted."""
    if await db.get("hops", "seeded", PEOPLE):
        return False
    base = {"stream": PEOPLE, "ttl": -1}
    try:
        await db.write("hops", PEOPLE, create=[{**base, "id": "seeded", "type": "seeded", "at": now_iso()},
                                               *({**base, "id": f"case_{c['code']}", "type": "case", "number": c["id"], "case": c} for c in SEED)])
    except Conflict:
        pass  # another app was faster
    return True


async def case_of(db, code: str | None) -> dict | None:
    return next((c for c in await cases(db) if c["code"] == code), None) if code else None


async def known_case(db, code: str | None) -> str | None:
    return code if await case_of(db, code) else None


async def _pause(attempt: int) -> None:
    await asyncio.sleep(random.uniform(0, min(0.02 * 2**attempt, 0.5)))


# ---- Hops: one numbered list, so that a screen can continue from where it was ----


async def add_hops(db, item_id: str, case_id: str | None, about: str, hops: list[tuple[str, str, str, str]]) -> None:
    """hops: (from, to, kind, says). `about` names the step they belong to. Adding the same step again does nothing.

    The counter and the hops are written together, so a number is never skipped or used twice.
    """
    if not hops:
        return
    ids = ["hop_" + hashlib.sha256(f"{item_id}|{about}|{n}".encode()).hexdigest()[:24] for n in range(len(hops))]
    async with db.hop_lock:  # within one app. Between apps, the refused write below does the same
        for attempt in range(40):
            if await db.get("hops", ids[0], "all"):
                return
            counter = await db.get("hops", "counter", "all")
            c = counter or {"id": "counter", "stream": "all", "type": "counter", "seq": 0, "ttl": -1}
            if c.get("reset") and not about.startswith("reset") and not await active(db, item_id):
                return  # an agent was still busy with it when everything was reset
            new = [{"id": i, "stream": "all", "type": "hop", "seq": c["seq"] + n + 1, "at": now_iso(), "itemId": item_id, "caseId": case_id,
                    "from": a, "to": b, "kind": kind, "says": says} for n, (i, (a, b, kind, says)) in enumerate(zip(ids, hops))]
            c["seq"] += len(hops)
            try:
                return await db.write("hops", "all", create=new if counter else [c, *new], replace=[c] if counter else [])
            except Conflict:
                await _pause(attempt)
    raise Conflict("hops")


async def _since(db) -> dict:
    """The last reset. Everything up to it is inactive: kept, but not shown and not worked on."""
    c = await db.get("hops", "counter", "all")
    return (c or {}).get("reset") or {"seq": 0, "tick": 0, "at": ""}


async def active(db, item_id: str) -> bool:
    tick = (await _since(db))["tick"]
    if not tick:
        return True
    d = await db.get("items", item_id, item_id)
    return bool(d) and d["arrival"] > tick


async def reset(db) -> dict:
    """Makes everything so far inactive, in one write. Then it stops the work that was still waiting. Safe to run twice."""
    async with db.hop_lock:
        for attempt in range(40):
            counter = await db.get("hops", "counter", "all")
            c = counter or {"id": "counter", "stream": "all", "type": "counter", "seq": 0, "ttl": -1}
            now = c["reset"] = {"seq": c["seq"], "tick": tick(), "at": now_iso()}
            c["seq"] += 1
            hop = {"id": f"hop_reset_{c['seq']}", "stream": "all", "type": "hop", "seq": c["seq"], "at": now["at"], "itemId": f"reset_{c['seq']}", "caseId": None,
                   "from": "officer", "to": "vault", "kind": "reset", "says": "Everything was reset. The room starts empty"}
            try:
                await db.write("hops", "all", create=[hop] if counter else [c, hop], replace=[c] if counter else [])
                break
            except Conflict:
                await _pause(attempt)
        else:
            raise Conflict("hops")

    def stop(d):
        d.update(next=None, status="inactive", claimedBy=None, claimUntil=0)
    while late := await db.find("unfinished", 100, tick=now["tick"]):
        for d in late:
            await change_item(db, d["id"], stop)
    while waiting := [r for r in await db.find("waiting", 200) if r["createdAt"] <= now["at"]]:
        for r in waiting:
            try:
                await db.write("releases", r["itemId"], replace=[{**r, "status": "inactive"}])
            except Conflict:
                pass  # just decided, or stopped by someone else
    return now


async def wipe(db) -> dict:
    """Deletes everything but the cases that were there from the start. There is no way back. A reset first, so that no agent writes after it."""
    now = await reset(db)
    gone = {"recordings": await db.audio.wipe(now["tick"]) if db.audio else 0}
    return gone | {name: await db.wipe(name, **now) for name in ("releases", "items", "people", "messages")}


async def history(db, limit: int = 400) -> dict:
    """The latest messages since the reset, and where to go on listening."""
    last = await last_hop(db)
    start = max((await _since(db))["seq"], last - limit)
    hops = await hops_after(db, start, limit)
    return {"last": hops[-1][0] if hops else last, "hops": [h for _, h in hops if h["kind"] != "reset"]}


async def last_hop(db) -> int:
    c = await db.get("hops", "counter", "all")
    return c["seq"] if c else 0


async def hops_after(db, seq: int, limit: int = 200) -> list[tuple[int, dict]]:
    rows = await db.find("hops", limit, partition="all", seq=seq)
    return [(r["seq"], {k: r[k] for k in ("id", "at", "itemId", "caseId", "from", "to", "kind", "says")}) for r in rows]


async def within_budget(db, limit: int, what: str = "budget") -> bool:
    """Counts today's items that go to the models. The API is open to anyone, and models cost money."""
    day = f"{what}-{now_iso()[:10]}"
    async with db.budget_lock:  # within one app, or the one that has to try again holds up an alert
        for attempt in range(40):
            b = await db.get("hops", day, "all")
            if (b["used"] if b else 0) >= limit:
                return False
            try:
                if b:
                    b["used"] += 1
                    await db.write("hops", "all", replace=[b])
                else:
                    await db.write("hops", "all", create=[{"id": day, "stream": "all", "type": "budget", "used": 1}])
                return True
            except Conflict:
                await _pause(attempt)
    return False


# ---- Items ----
async def add_item(db, item: dict, source: str | None = None) -> str:
    subject, text = item.get("subject"), item.get("text")
    return await _arrive(db, new_id("itm"), item, source or SOURCE[item["channel"]], is_danger(full_text(subject, text)),
                         mime="text/plain", contentHash=content_hash(subject, text), status="received", next="mark")


async def add_recording(db, data: bytes, mime: str, seconds: float, ending: str, about: dict) -> str:
    """Held as Secret until there are words to judge. The draft can only raise an alarm: worker.hear reads it."""
    item_id = new_id("itm")
    path = f"{tick()}/{item_id}.{ending}"
    await db.audio.put(path, data, mime)  # first, so that no item points at nothing
    return await _arrive(db, item_id, {**about, "channel": "phone"}, "calls", is_danger(about.get("draft") or ""), mime=mime, contentHash=None, status="transcribing",
                         next="hear", seconds=seconds, blob=path, held=True, draft=about.get("draft"), transcript=None)


async def recording(db, item_id: str) -> tuple[bytes, str] | None:
    d = await db.get("items", item_id, item_id)
    if not d or not d.get("blob") or not db.audio or d["arrival"] <= (await _since(db))["tick"]:
        return None
    data = await db.audio.get(d["blob"])
    return (data, d["mime"]) if data else None


async def _arrive(db, item_id: str, item: dict, source: str, urgent: bool, **more) -> str:
    case_id, arrival = await known_case(db, item.get("caseHint")), tick()
    await db.write("items", item_id, create=[{
        **{k: item.get(k) for k in ("office", "language", "form", "messages", "caseHint", "contact")},
        "id": item_id, "channel": item["channel"], "from": source, "receivedAt": now_iso(), "subject": item.get("subject"), "text": item.get("text"), "mark": None, "route": None, "caseId": case_id, "steps": {},
        **({"followUp": True, "texting": "idle", "thread": []} if item.get("followUp") else {}),
        **more, "claimedBy": None, "claimUntil": 0, "tries": 0, "arrival": arrival, "rank": arrival - (FIRST if urgent else 0)}])
    await add_hops(db, item_id, case_id, "arrive", [(source, "classify", "arrive", ARRIVED[source])])
    return item_id


async def get_item(db, item_id: str) -> dict | None:
    d = await db.get("items", item_id, item_id)
    if not d or d["arrival"] <= (await _since(db))["tick"]:
        return None
    return {k: d[k] for k in _SHOWN} | {k: d[k] for k in _VOICE if k in d}


async def change_item(db, item_id: str, change: Callable[[dict], bool | None]) -> dict | None:
    """Reads it, changes it, and tries again if someone else was faster. The change can stop it by returning False."""
    for attempt in range(20):
        d = await db.get("items", item_id, item_id)
        if d is None or change(d) is False:
            return None
        try:
            await db.write("items", item_id, replace=[d])
            return d
        except Conflict:
            await _pause(attempt)
    raise Conflict(item_id)


# ---- Releases ----
async def add_release(db, r: dict) -> bool:
    """False when this item has already been put to this agency."""
    item_id, now = r["itemId"], tick()
    if not await active(db, item_id):
        return False
    r = {**r, "id": f"rel_{item_id.removeprefix('itm_')}_{r['to']}", "type": "release", "createdAt": now_iso(),
         "status": "sent" if r["human"] == "none" else "waiting", "rank": now - (FIRST if r["human"] == "after" else 0)}
    try:
        await db.write("releases", item_id, create=[r])
        return True
    except Conflict:
        return False


async def waiting_releases(db) -> list[dict]:
    """Life at risk first: those have already been sent, and need a look soonest."""
    return [{k: r[k] for k in _RELEASE} for r in await db.find("waiting", 200)]


async def decide_release(db, release_id: str, approve: bool, by: str) -> str:
    """ok | missing | decided. Two officers at once: the first one wins, and nothing is sent twice."""
    item_id = "itm_" + release_id.removeprefix("rel_").rpartition("_")[0]
    r = await db.get("releases", release_id, item_id)
    if not r or r["type"] != "release" or r["status"] == "inactive" or not await active(db, item_id):
        return "missing"
    answer = "decided"
    if r["status"] == "waiting":
        saw = {k: r[k] for k in _RELEASE}
        r["status"] = "approved" if approve else "refused"
        decision = {"id": f"decision_{release_id}", "itemId": item_id, "type": "decision", "releaseId": release_id, "approved": approve,
                    "decided_by": by, "decided_at": now_iso(), "saw": saw}
        try:
            await db.write("releases", item_id, create=[decision], replace=[r])
            answer = "ok"
        except Conflict:
            r = await db.get("releases", release_id, item_id)
    if r["status"] in ("approved", "refused"):
        await _announce(db, r)  # also after "decided": the app that decided may have died before it got here
    return answer


async def close_releases(db, case_id: str, by: str) -> None:
    """The arrest is made. What went out already needs no review, and what still waited for a yes is not sent."""
    mine = [r for r in await db.find("waiting", 500) if r["caseId"] == case_id]
    for r in mine:
        with contextlib.suppress(Conflict):  # just decided by a person
            await db.write("releases", r["itemId"], replace=[{**r, "status": "sent" if r["human"] == "after" else "closed", "closedBy": by}])
    for item_id in {r["itemId"] for r in mine}:
        await _all_decided(db, item_id)


async def _all_decided(db, item_id: str) -> None:
    if not await db.find("waiting", 1, partition=item_id):
        def done(d):
            if d["status"] != "waiting":
                return False
            d["status"] = "done"
        await change_item(db, item_id, done)


async def _announce(db, r: dict) -> None:
    ok, name = r["status"] == "approved", AGENCIES[r["to"]]["name"]
    if r["human"] == "after":
        hop = ("officer", "exchange", "ok" if ok else "deny", f"{name}: already sent. Reviewed, and {'agreed' if ok else 'not agreed'}")
    elif ok:
        hop = ("exchange", r["to"], r["verdict"], sent_says(name, r["verdict"], r["masked"]))
    else:
        hop = ("exchange", r["to"], "deny", f"{name}: refused by the release officer")
    await add_hops(db, r["itemId"], r["caseId"], f"decide:{r['to']}", [hop])
    await _all_decided(db, r["itemId"])


def sent_says(name: str, verdict: str, masked: bool) -> str:
    return f"{name}: {'full report' if verdict == 'full' else 'tear line only'}{', name hidden' if masked else ''}"
