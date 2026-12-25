"""The Exchange: decides who may be told, and queues what a release officer has to see.

The step that calls it (an agent that proposes who needs to know, and drafts the tear line) isn't built yet.
"""
import time

from psycopg_pool import AsyncConnectionPool

from .rules.policy import AGENCIES, compose, decide
from .rules.sentinel import Sentinel
from .store import add_hops, new_id, sent_says


async def share(db: AsyncConnectionPool, item_id: str, case_id: str | None, packet: dict, to: str) -> dict:
    """Safe to run twice: nothing is sent, or put to an officer, a second time."""
    d = decide(packet, to)
    name = AGENCIES.get(to, {}).get("name", to)
    m = compose(packet, d)
    if m:
        quiet = d["verdict"] == "tearline" or packet["originatorControl"]
        alarm = Sentinel().inspect({"id": "once", "from": "exchange", "to": to, "at": time.time() * 1000, "signed": True, "text": m["text"],
                                    "level": m["level"], "secrets": [packet["source"]] if quiet else []})
        if alarm["alarm"]:
            async with db.connection() as conn:
                await add_hops(conn, item_id, case_id, [("sentinel", "officer", "alert", alarm["says"])])
            return {**d, "verdict": "hold", "rule": alarm["says"], "human": "before"}
    if not m:
        async with db.connection() as conn:
            hop = ("exchange", "officer", "hold", f"{name}: held. {d['rule']}") if d["verdict"] == "hold" else ("exchange", to, "deny", f"{name}: refused. {d['rule']}")
            if to in AGENCIES:
                await add_hops(conn, item_id, case_id, [hop])
        return d
    async with db.connection() as conn:
        added = await conn.execute(
            """insert into dragnet.releases (id, item_id, case_id, receiver, verdict, rule, human, level, body, masked, status)
               values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) on conflict (item_id, receiver) do nothing""",
            (new_id("rel"), item_id, case_id, to, d["verdict"], d["rule"], d["human"], m["level"], m["text"], d["masked"],
             "sent" if d["human"] == "none" else "waiting"))
        if not added.rowcount:
            return d
        if d["human"] != "none":
            await conn.execute("update dragnet.items set status = 'waiting' where id = %s", (item_id,))
        if d["human"] == "before":
            await add_hops(conn, item_id, case_id, [("exchange", "officer", "approve", f"Release to {name}? {d['rule']}")])
        else:
            await add_hops(conn, item_id, case_id, [("exchange", to, d["verdict"], sent_says(name, d["verdict"], d["masked"]))])
    return d
