"""What happens when an agent is stuck. First it tries to help itself. Then a person decides, and the agents learn from the answer.

1. A model gives no answer: the same agent tries again, later and later, up to len(DELAYS) more times.
2. The skeptic disagrees: the case agent gets the doubts, and thinks again once. See agents.py.
3. Still stuck, or too unsure: it stays in the queue until a person decides.

If the tipper may be texted, the Contact agent asks a question meanwhile. An answer starts the tip again, and takes it off the queue. See texting.py.
An alert about danger is in the queue too, until a person says that they have seen it, or the person it is about is arrested.
Whatever needs a person is there from the first moment, also while an agent is still trying. So nothing waits unseen.
No model is retrained. What people decided is shown to the agents as examples, and code still decides what a model may only suggest.
"""
import time

from . import texting
from .store import _since, add_hops, close_releases, change_item, now_iso, tick, within_budget

DELAYS = (20, 60, 180)  # seconds before each new try
LESSONS = 6  # the latest decisions that an agent gets to see


def turn(item: dict) -> str:
    """Part of the name of a step's messages, so that a second round is not taken for a repeat of the first."""
    n = [item.get(k, 0) for k in ("rounds", "fixes", "asked", "replies")]
    return f":{'.'.join(map(str, n))}" if any(n) else ""


def _trying(item: dict, r) -> bool:
    return bool(r.stuck and r.again and item.get("fixes", 0) < len(DELAYS))


def messages(item: dict, step: str, r) -> list[tuple[str, str, str, str]]:
    """What the control center hears. A new try that fails too says nothing, until the last one."""
    v, n = item.get("review"), item.get("fixes", 0)
    if r.stuck and n:
        return [] if _trying(item, r) or not r.again else [(step, "officer", "hold", f"Still stuck after {n + 1} tries. A person has to decide")]
    if not r.stuck and v and v["state"] == "trying" and v["step"] == step:
        return [(step, "officer", "ok", "Solved on another try. Nobody is needed"), *r.hops]
    return r.hops


def note(d: dict, step: str, r) -> None:
    """Changes the item, in the same write that saves the answer."""
    v, n = d.get("review"), d.get("fixes", 0)
    if r.stuck:
        same = v and v["step"] == step and v["state"] != "closed"
        d["review"] = {"step": step, "why": r.stuck, "at": v["at"] if same else now_iso(), "state": "trying" if _trying(d, r) else "open", "tries": n + 1}
        if _trying(d, r):
            d.update(next=step, claimUntil=time.time() + DELAYS[n], fixes=n + 1)
    elif v and v["state"] != "closed" and v["step"] == step:
        d["review"], d["fixes"] = {**v, "state": "closed", "by": "agent"}, 0


def _danger(d: dict) -> bool:
    return bool((d["route"] or {}).get("alert") or (d["steps"].get("intake") or {}).get("danger"))


def _stuck(d: dict) -> bool:
    return (d.get("review") or {}).get("state") in ("open", "trying")


def choices(d: dict) -> list[str]:
    """again: let the agent try once more. go_on: the recommendation is good enough. file: do nothing with it. seen: a person has read the alert."""
    if not _stuck(d):
        return ["seen"] if _danger(d) and "alertSeen" not in d else []
    step, found = d["review"]["step"], d["steps"].get("case") or {}
    if step == "mark" and (d["route"] or {}).get("endpoint") == "quarantine":
        return ["file"]  # no agent may read it, whoever asks
    ready = step in ("case", "skeptic") and found.get("recommendation") in ("act", "watch") and d["caseId"]
    return [*(["go_on"] if ready else []), "again", "file"]


async def queue(db) -> list[dict]:
    """Everything that needs a person: danger first, then the oldest."""
    since = (await _since(db))["tick"]
    found = {d["id"]: d for name in ("reviews", "alerts") for d in await db.find(name, 100, since=since)}
    return [_shown(d) for d in sorted(found.values(), key=lambda d: (not _danger(d), not _stuck(d), d["arrival"]))]


def _shown(d: dict) -> dict:
    s, alert = d["steps"], {"step": "intake" if (d["steps"].get("intake") or {}).get("danger") else "mark", "why": "Someone may be in danger", "at": d["receivedAt"], "state": "open", "tries": 0}
    found, doubts = s.get("case") or {}, s.get("skeptic") or {}
    return {"itemId": d["id"], "caseId": d["caseId"], "receivedAt": d["receivedAt"], "channel": d["channel"], "subject": d["subject"], "text": texting.words({**d, "subject": None}) or d.get("draft"),
            "kind": "stuck" if _stuck(d) else "alert", "danger": _danger(d),
            **{k: (d["review"] if _stuck(d) else alert)[k] for k in ("step", "why", "at", "state", "tries")}, "choices": choices(d),
            "recommended": {k: found[k] for k in ("recommendation", "action", "confidence")} if "recommendation" in found else None,
            "doubts": doubts.get("objections", []), "texting": d.get("texting") == "asked"}


async def decide(db, item_id: str, decision: str, why: str | None, by: str, limit: int) -> str:
    """ok | missing | decided | cannot | limit. Two people at once: the first one wins."""
    if not (d := await db.get("items", item_id, item_id)) or not (d.get("review") or _danger(d)) or d["arrival"] <= (await _since(db))["tick"]:
        return "missing"
    if not choices(d):
        return "decided"
    if decision not in choices(d):
        return "cannot"
    if decision == "again" and not await within_budget(db, limit):  # it costs as much as a new tip
        return "limit"
    before = {}

    def change(d: dict):
        if decision not in choices(d):
            return False
        before.update(d)
        if _danger(d):  # whoever decides about it has read it
            d["alertSeen"] = {"at": now_iso(), "by": by}
        if decision == "seen":
            return
        step = d["review"]["step"]
        if d.get("followUp") and decision != "again":
            d["texting"] = "closed"  # an answer that comes later changes nothing any more
        d.update(claimedBy=None, claimUntil=0, tries=0, fixes=0, asked=d.get("asked", 0) + 1)
        if decision == "again":
            d.update(next="classify" if step == "mark" else step, status={"mark": "routed", "hear": "transcribing", "transcriber": "transcribing"}.get(step, "read"),
                     review={**d["review"], "state": "closed" if step == "mark" else "trying", "tries": 0} | ({"by": by} if step == "mark" else {}))
        else:
            d.update(next="liaison" if decision == "go_on" else None, status="read" if decision == "go_on" else "done",
                     review={**d["review"], "state": "closed", "by": by, "decision": decision})
    if not (d := await change_item(db, item_id, change)):
        return "decided"
    if decision == "seen":
        await add_hops(db, item_id, d["caseId"], "review:seen", [("officer", "vault", "ok", "A person has seen the alert")])
        return "ok"
    hop = {"go_on": ("officer", "liaison", "ok", "A person decided: go ahead"), "file": ("officer", "vault", "result", "A person decided: file it"),
           "again": ("officer", d["next"] or "vault", "read", "A person asked for another try")}[decision]
    await add_hops(db, item_id, d["caseId"], f"review:{d['asked']}", [hop])
    found, facts = before["steps"].get("case") or {}, (before["steps"].get("intake") or {}).get("facts", [])
    if decision != "again" and "recommendation" in found:
        await db.write("releases", item_id, create=[{
            "id": f"lesson_{item_id.removeprefix('itm_')}_{d['asked']}", "itemId": item_id, "type": "lesson", "createdAt": now_iso(), "rank": -tick(), "by": by, "step": before["review"]["step"],
            "facts": [f["what"] for f in facts], "recommended": {k: found[k] for k in ("recommendation", "action", "confidence")},
            "doubts": (before["steps"].get("skeptic") or {}).get("objections", []), "decided": "went ahead" if decision == "go_on" else "did nothing with it", "why": why}])
    return "ok"


async def settle(db, case_id: str) -> None:
    """After an arrest, nobody has to decide about that person's tips any more. What comes in later can need a person again."""
    since, by = (await _since(db))["tick"], "the arrest"

    def change(d: dict):
        if d["caseId"] != case_id or not choices(d):
            return False
        if _danger(d):
            d["alertSeen"] = {"at": now_iso(), "by": by}
        if _stuck(d) and not d["claimedBy"]:  # an agent that is working on it finishes first, like the one that led to the arrest
            if d.get("followUp"):
                d["texting"] = "closed"
            d.update(claimedBy=None, claimUntil=0, tries=0, fixes=0, next=None, status="done", review={**d["review"], "state": "closed", "by": by})
    for d in {d["id"]: d for name in ("reviews", "alerts") for d in await db.find(name, 500, since=since)}.values():
        if d["caseId"] == case_id:
            await change_item(db, d["id"], change)
    await close_releases(db, case_id, by)


async def lessons(db) -> list[dict]:
    """What people decided lately, for the agents to learn from. A reset keeps them. A wipe doesn't."""
    return [{**{k: r[k] for k in ("facts", "recommended", "doubts", "decided")}, "why": texting.without_links(r["why"])} for r in await db.find("lessons", LESSONS)]
