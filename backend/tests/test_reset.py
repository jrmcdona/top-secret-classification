"""Starting over while others are still at work."""
import asyncio
from dataclasses import replace

import pytest
from dragnet import exchange, people, store, worker
from dragnet.db import Memory
from run import PACKET

TIP = {"channel": "web", "text": "I saw Maren Ostlund at the ferry."}


def run(work):
    return asyncio.run(work)


async def shown(db):
    return [h["kind"] for h in (await store.history(db))["hops"]]


@pytest.mark.parametrize("start_over", [store.reset, store.wipe])
def test_an_agent_that_was_busy_leaves_nothing_behind(start_over):
    async def go():
        db, item_id = Memory(), None
        item_id = await store.add_item(db, TIP)

        async def slow(db_, item, llm):
            await start_over(db)
            await store.add_item(db, {**TIP, "text": "Something new"})
            await exchange.share(db, item_id, None, PACKET, "state")
            return replace(await worker.mark(db_, item), next="intake")
        await worker.work_one(db, step=slow)
        assert await shown(db) == ["arrive"]
        assert not await store.waiting_releases(db)
        assert await store.get_item(db, item_id) is None
        old = await db.get("items", item_id, item_id)
        assert old is None or (old["next"], old["status"]) == (None, "inactive")
    run(go())


def test_a_screen_that_was_away_is_not_sent_what_was_reset():
    async def go():
        db = Memory()
        for n in range(5):
            await store.add_item(db, {**TIP, "text": f"Tip {n}"})
        now = await store.reset(db)
        assert now["seq"] == 5 and [h["kind"] for _, h in await store.hops_after(db, now["seq"])] == ["reset"]
    run(go())


def test_tips_sent_during_a_reset_are_either_shown_or_not_but_never_lost():
    async def go():
        db = Memory()
        ids = [i for i in await asyncio.gather(*(store.add_item(db, {**TIP, "text": f"Tip {n}"}) for n in range(40)), store.reset(db)) if isinstance(i, str)]
        assert len(ids) == 40 and all([await db.get("items", i, i) for i in ids])
        while await worker.work_one(db):
            pass
        for i in ids:
            d = await store.get_item(db, i)
            assert d is None or d["status"] == "routed"
    run(go())


def test_many_waiting_items_are_all_stopped():
    async def go():
        db = Memory()
        for n in range(250):
            await store.add_item(db, {**TIP, "text": f"Tip {n}"})
        await store.reset(db)
        assert not await worker.work_one(db)
    run(go())


def test_history_is_the_latest_and_continues_without_a_gap():
    async def go():
        db = Memory()
        for n in range(30):
            await store.add_item(db, {**TIP, "text": f"Tip {n}"})
        h = await store.history(db, 10)
        assert len(h["hops"]) == 10 and h["last"] == 30
        await store.add_item(db, TIP)
        assert len(await store.hops_after(db, h["last"])) == 1
    run(go())


def test_two_resets_at_once():
    async def go():
        db = Memory()
        await people.arrest(db, "DN-401", "x")
        await asyncio.gather(store.reset(db), store.reset(db), people.reset(db, "x"), people.reset(db, "x"))
        assert not any(c["state"] == "in custody" for c in await people.everyone(db, None))
    run(go())
