"""Marks and routes what has arrived. Plain code: it works when every model is down.

One item is one transaction. If the worker dies in the middle, nothing was saved, and the item is taken again.
"""
import asyncio
import logging

from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

from .rules.classify import classify
from .rules.router import full_text, route
from .store import NAMES, add_hops, known_case

log = logging.getLogger("dragnet.worker")


async def work_one(db: AsyncConnectionPool) -> bool:
    """Handles the next item, urgent ones first. False when nothing is waiting."""
    item_id = None
    try:
        async with db.connection() as conn:
            r = await (await conn.execute(
                "select * from dragnet.items where status = 'received' order by urgent desc, arrival limit 1 for update skip locked")).fetchone()
            if not r:
                return False
            item_id = r["id"]
            seen = await (await conn.execute("select 1 from dragnet.items where content_hash = %s and arrival < %s limit 1",
                                             (r["content_hash"], r["arrival"]))).fetchone()
            mark = classify(full_text(r["subject"], r["body"]), NAMES, r["source"])
            routed = route({"subject": r["subject"], "text": r["body"], "mime": r["mime"], "form": r["form"],
                            "messages": r["messages"], "contentHash": r["content_hash"]}, seen=bool(seen))
            hops = [("classify", "vault", "store", "Sealed copy stored"),
                    ("classify", "router", "mark", f"{mark['level']}. {mark['why'][0]}")]
            if routed["alert"]:
                hops.append(("router", "officer", "alert", "Danger now. The duty officer is awake"))
            to = "officer" if routed["endpoint"] == "quarantine" else "fbi"
            hops.append(("router", to, "read", f"Routed to {routed['endpoint']}"))
            await conn.execute("update dragnet.items set mark = %s, route = %s, status = 'routed' where id = %s",
                               (Jsonb({**mark, "confirmedBy": None}), Jsonb(routed), item_id))
            await add_hops(conn, item_id, known_case(r["case_hint"]), hops)
        return True
    except Exception:
        if item_id is None:
            raise
        log.exception("item %s failed", item_id)
        # Set it aside for a person, so that one bad item can't block the rest.
        async with db.connection() as conn:
            done = await conn.execute("update dragnet.items set status = 'failed' where id = %s and status = 'received'", (item_id,))
            if done.rowcount:
                await add_hops(conn, item_id, None, [("router", "officer", "alert", "An item could not be processed. A person has to read it")])
        return True


async def run(db: AsyncConnectionPool, idle: float = 0.5) -> None:
    while True:
        try:
            busy = await work_one(db)
        except Exception:
            log.exception("the worker can't reach the database")
            busy = False
            await asyncio.sleep(2)
        if not busy:
            await asyncio.sleep(idle)
