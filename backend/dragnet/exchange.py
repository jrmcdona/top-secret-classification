"""The Exchange: decides who may be told, and queues what a release officer has to see. The liaison agent calls it."""
import time

from .rules.policy import AGENCIES, compose, decide
from .rules.sentinel import Sentinel
from .store import add_hops, add_release, change_item, sent_says

AGAIN = {"told": "already told", "waiting": "still waiting for Local Authorities", "refused": "Local Authorities said no earlier", "closed": "not sent before the arrest"}


async def share(db, item_id: str, case_id: str | None, packet: dict, to: str, turn: str = "") -> dict:
    """Safe to run twice: nothing is sent, or put to an officer, a second time.

    turn: which round of the agents this is, from review.turn. It is kept on the release. So a step that starts again after a crash
    is told from a later round: the first finishes its own message, and the second says that nothing new was sent.
    """
    d, about = decide(packet, to), f"share:{to}{turn}"
    name = AGENCIES.get(to, {}).get("name", to)
    old = await db.get("releases", f"rel_{item_id.removeprefix('itm_')}_{to}", item_id) if to in AGENCIES else None
    if old and old.get("turn", "") != turn:  # put to them in an earlier round. Whatever the rules say now, nothing goes out again
        # Its own message first, in case whoever shared it died before saying so. If it is there already, this does nothing.
        await add_hops(db, item_id, case_id, f"share:{to}{old.get('turn', '')}", [_says(name, to, old)])
        before = {"waiting": "waiting", "refused": "refused", "closed": "closed"}.get(old["status"], "told") if old["human"] == "before" else "told"
        await add_hops(db, item_id, case_id, about, [("exchange", "vault", "result", f"{name}: {AGAIN[before]}. Nothing new was sent")])
        return {**d, **{k: old[k] for k in ("verdict", "rule", "human", "masked")}, "before": before}
    m = compose(packet, d)
    if not m:
        hop = ("exchange", "officer", "hold", f"{name}: held. {d['rule']}") if d["verdict"] == "hold" else ("exchange", to, "deny", f"{name}: refused. {d['rule']}")
        if to in AGENCIES:
            await add_hops(db, item_id, case_id, about, [hop])
        return d
    quiet = d["verdict"] == "tearline" or packet["originatorControl"]
    alarm = Sentinel().inspect({"id": "once", "from": "exchange", "to": to, "at": time.time() * 1000, "signed": True, "text": m["text"],
                                "level": m["level"], "secrets": [packet["source"]] if quiet else []})
    if alarm["alarm"]:
        await add_hops(db, item_id, case_id, about, [("sentinel", "officer", "alert", alarm["says"])])
        return {**d, "verdict": "hold", "rule": alarm["says"], "human": "before"}
    new = await add_release(db, {"itemId": item_id, "caseId": case_id, "to": to, "verdict": d["verdict"], "rule": d["rule"], "human": d["human"],
                                 "level": m["level"], "text": m["text"], "masked": d["masked"], "turn": turn})
    if new and d["human"] != "none":
        def wait(item):
            item["status"] = "waiting"
        await change_item(db, item_id, wait)
    # Also when it isn't new: whoever added it may have died before this line. The same hop is never added twice.
    await add_hops(db, item_id, case_id, about, [_says(name, to, d)])
    return d


def _says(name: str, to: str, d: dict) -> tuple[str, str, str, str]:
    """d: a decision, or the release that was made from one."""
    if d["human"] == "before":
        return "exchange", "officer", "approve", f"Release to {name}? {d['rule']}"
    return "exchange", to, d["verdict"], sent_says(name, d["verdict"], d["masked"])
