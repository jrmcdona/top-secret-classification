"""The Exchange: decides who may be told, and queues what a release officer has to see. The liaison agent calls it."""
import time

from .rules.policy import AGENCIES, compose, decide
from .rules.sentinel import Sentinel
from .store import add_hops, add_release, change_item, sent_says


async def share(db, item_id: str, case_id: str | None, packet: dict, to: str) -> dict:
    """Safe to run twice: nothing is sent, or put to an officer, a second time."""
    d, about = decide(packet, to), f"share:{to}"
    name = AGENCIES.get(to, {}).get("name", to)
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
                                 "level": m["level"], "text": m["text"], "masked": d["masked"]})
    if new and d["human"] != "none":
        def wait(item):
            item["status"] = "waiting"
        await change_item(db, item_id, wait)
    # Also when it isn't new: whoever added it may have died before this line. The same hop is never added twice.
    hop = ("exchange", "officer", "approve", f"Release to {name}? {d['rule']}") if d["human"] == "before" else \
          ("exchange", to, d["verdict"], sent_says(name, d["verdict"], d["masked"]))
    await add_hops(db, item_id, case_id, about, [hop])
    return d
