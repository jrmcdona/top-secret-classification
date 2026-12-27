"""How work is handed on. Every item says which step is `next`, and each step's worker looks for its own name there.

1. Claim the item for a short time. If two try, one is refused.
2. Do the work.
3. Save the answer and the name of the next step, in one write. That change wakes the next agent.

A worker that dies leaves its claim behind. When the claim runs out, another one starts the step again.
So a step can run twice, but its answer is saved once, and its messages appear once.
"""
import asyncio
import logging
import os
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from .db import Conflict, Unavailable
from . import review, texting, tracing
from .names import spellings
from .rules.classify import LEVELS, classify
from .rules.router import full_text, is_danger, route
from .store import _since, add_hops, cases, change_item, new_id, now_iso, within_budget

log = logging.getLogger("dragnet.worker")
CLAIM_SECONDS = 100  # longer than every try of every model in llm.py together
MAX_TRIES = 3
SWEEP_SECONDS = 15  # how often to look for claims that ran out
DAILY_ITEMS = int(os.environ.get("DAILY_ITEMS", "200"))
DAILY_RECORDINGS = int(os.environ.get("DAILY_RECORDINGS", "50"))  # two minutes each at most, so about 0.60 dollars a day


@dataclass
class Result:
    hops: list[tuple[str, str, str, str]] = field(default_factory=list)
    next: str | None = None
    status: str | None = None  # None leaves it as it is
    record: dict | None = None  # what the agent answered
    changes: dict = field(default_factory=dict)
    stuck: str | None = None  # why a person has to look. Set by code, never by a model
    again: bool = False  # another try may help
    wait: int = 0  # seconds before the next step may start


Step = Callable[..., Awaitable[Result]]


DANGER = ("router", "officer", "alert", "Danger now. Local Authorities are alerted")
DRAFT = "words in the sender's draft that suggest danger now"


async def hear(db, item: dict, llm=None) -> Result:
    """The first step for a recording. Plain code, inside the API, so that a life at risk doesn't wait for the transcript.

    The draft can raise an alarm, and nothing else. What the recording is about is decided from the transcript.
    """
    routed = route(item)
    hops = [("classify", "vault", "store", "Sealed copy stored. Held as Secret until it is transcribed")]
    if is_danger(item["draft"] or ""):
        routed = {**routed, "alert": True, "why": [DRAFT, *routed["why"]]}
        hops.append(DANGER)
    hops.append(("router", "transcriber", "read", f"Routed to {routed['endpoint']}"))
    return Result(hops, "transcriber", "transcribing", changes={"route": routed})


async def mark(db, item: dict, llm=None) -> Result:
    """The first step for text, and for a recording once it is text. Plain code, inside the API: it works when every model is down."""
    voice, answered = bool(item.get("transcript")), bool(texting.replies(item))
    warned = voice and not answered and item["route"]["alert"]
    seen = not answered and bool(await db.find("same", 1, hash=item["contentHash"], arrival=item["arrival"], since=(await _since(db))["tick"]))
    text = texting.words(item)
    # The mark covers the whole record, so it counts what is in a draft too.
    names, words = [c["n"] for c in await cases(db)], full_text(text, item.get("draft"))
    names += [w for written in spellings(words, names).values() for w in written]  # "Ray Coulter" is a name too
    level, routed = classify(words, names, item["from"]), route({**item, "subject": None, "text": text} | ({"mime": "text/plain"} if voice else {}), seen=seen)
    if level["level"] == "Unclassified" and item["caseId"]:
        level = {"level": "Sensitive", "why": ["It is about a person in an open case"], "confirm": False}
    if answered and LEVELS.index(level["level"]) < LEVELS.index(item["mark"]["level"]):
        level = {k: item["mark"][k] for k in ("level", "why", "confirm")}  # an answer can raise the mark, and never lower it
    hops = [] if voice or answered else [("classify", "vault", "store", "Sealed copy stored")]
    hops.append(("classify", "router", "mark", f"{level['level']}. {level['why'][0]}"))
    if routed["alert"] and not warned:
        hops.append(DANGER)
    if warned:  # an alarm is never taken back
        routed = {**routed, "alert": True, "why": [DRAFT, *routed["why"]]}
    person = routed["endpoint"] == "quarantine"
    following = None if person or routed["endpoint"] == "rules" else "classify"
    if following and not await within_budget(db, DAILY_ITEMS):
        following = None
        person = True
        hops.append(("router", "officer", "hold", "Today's limit for the agents is reached. A person has to read it"))
    # To whoever really gets it next: a person, the first agent, or nobody but the FBI's files.
    hops.append(("router", "officer" if person else following or "fbi", "read", f"Routed to {routed['endpoint']}{'. Classification checks the mark' if following else ''}"))
    stuck = None if not person else "It may be harmful, so no agent may read it" if routed["endpoint"] == "quarantine" else "Today's limit for the agents is reached"
    return Result(hops, following, "routed", stuck=stuck, changes={"mark": {**level, "confirmedBy": None}, "route": routed} | ({"held": False} if voice else {}))


def unchecked(item: dict, error: str) -> Result:
    """Nobody checked the mark. It stands, and the item goes on: a failed mark check must never stop the danger check."""
    ruled = item["mark"]["level"]
    return Result([("classify", "router", "mark", f"{ruled}. The rules' mark stands"), ("classify", "officer", "hold", "Nobody checked the mark. The rules' mark stands"),
                   ("router", "intake", "read", "Fact Finder reads it")], "intake", record={"model": None, "error": error, "ruled": ruled, "raised": False})


def needs_listener(record: dict | None = None, again: bool = False) -> Result:
    """The recording stays held. A person listens to it, and sees the draft."""
    return Result([("transcriber", "officer", "alert", "A recording could not be turned into words. A person has to listen to it now")], status="needs_listener",
                  record=record, changes={"transcript": {"status": "failed"}}, stuck="It could not be turned into words", again=again)


async def work_one(db, name: str = "mark", step: Step = mark, llm=None) -> bool:
    """Handles the next item for this step, urgent ones first. False when nothing is waiting."""
    me = new_id("worker")
    for found in await db.find("due", 5, step=name, now=time.time()):
        found.update(claimedBy=me, claimUntil=time.time() + CLAIM_SECONDS, tries=found["tries"] + 1)
        try:
            await db.write("items", found["id"], replace=[found])
        except Conflict:
            continue  # another worker was faster
        await _do(db, name, step, llm, found, me)
        return True
    return False


async def _do(db, name: str, step: Step, llm, item: dict, me: str) -> None:
    item_id = item["id"]

    def mine(d: dict) -> bool:
        return d["claimedBy"] == me and d["next"] == name

    def let_go(d: dict):
        if not mine(d):
            return False
        d.update(claimedBy=None, claimUntil=0)

    try:
        if item["tries"] > MAX_TRIES:
            raise RuntimeError("tried too often")
        with tracing.step(name, item_id, tries=item["tries"]) as span:
            r = await step(db, item, llm)
            await add_hops(db, item_id, r.changes.get("caseId", item["caseId"]), name + review.turn(item), review.messages(item, name, r))
            span.set_attributes({"next": r.next or "nobody", "to_a_person": any(h[1] == "officer" for h in r.hops)})
    except asyncio.CancelledError:
        # Told to stop, for example by a new version. Give the item back at once.
        await asyncio.shield(change_item(db, item_id, let_go))
        raise
    except Unavailable:
        raise
    except Exception:
        log.exception("%s failed on %s, try %d", name, item_id, item["tries"])
        if item["tries"] < MAX_TRIES:
            await change_item(db, item_id, let_go)
            return
        # Set it aside for a person, so that one bad item can't block the rest.
        r = needs_listener() if item.get("held") else unchecked(item, "it failed too often") if name == "classify" else Result([("router", "officer", "alert", "An item could not be processed. A person has to read it")], status="failed", stuck="It could not be processed")
        await add_hops(db, item_id, item["caseId"], f"{name}:failed{review.turn(item)}", r.hops)

    def save(d: dict):
        if not mine(d):
            log.warning("%s was too slow with %s. Another worker has it", name, item_id)
            return False
        d.update(r.changes, next=r.next, claimedBy=None, claimUntil=time.time() + r.wait if r.wait else 0, tries=0)
        if r.status:
            d["status"] = r.status
        if r.record is not None:
            d["steps"][name] = {"at": now_iso(), **r.record}
        review.note(d, name, r)
    await change_item(db, item_id, save)


async def run(db, name: str = "mark", step: Step = mark, llm=None, every: float = 1.0) -> None:
    """Waits for changes to the items, and works until nothing is left."""
    bookmark, swept = None, 0.0
    while True:
        try:
            changed, bookmark = await db.changed(bookmark)
            if changed or time.monotonic() - swept > SWEEP_SECONDS or not swept:
                while await work_one(db, name, step, llm):
                    pass
                swept = time.monotonic()
        except Exception as e:
            log.error("%s: %s %s", name, type(e).__name__, e if isinstance(e, Unavailable) else "", exc_info=not isinstance(e, Unavailable))
            bookmark, swept = None, 0.0
            await asyncio.sleep(3)
        await asyncio.sleep(every)
