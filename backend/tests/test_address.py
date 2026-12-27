"""A place without an address: Contact asks for it before the case agent starts, and nothing can get stuck on it."""
import asyncio
import json
import re
from pathlib import Path

import pytest
from dragnet import people, store, texting, worker
from dragnet.agents import AGENTS
from dragnet.db import Memory
from dragnet.llm import Fake
from dragnet.rules.router import is_danger

NAMES = [n for c in store.SEED for n in (c["n"], *c["aka"])]
TIPS = json.loads(re.search(r"=\s*(\[.*\]);", (Path(__file__).parents[2] / "frontend/room/tips.js").read_text(encoding="utf-8"), re.S)[1])
TIP = {"channel": "web", "text": "I saw Ray Colter at a motel in Joplin, Missouri. White Ford F-150.", "contact": "312 555 0142", "followUp": True}
READ = {"danger": False, "caseCode": "DN-401", "facts": [{"what": "A white Ford", "quote": "White Ford F-150"}]}


async def run(db, **answers):
    llm = Fake({"Intake": READ, **answers})
    for _ in range(25):
        if not any([await worker.work_one(db, n, a, llm) for n, a in {"mark": worker.mark, **AGENTS}.items()]):
            return [n for n, _ in llm.asked]


async def start():
    db = Memory()
    i = await store.add_item(db, TIP)
    return db, i, await run(db)


async def held(db):
    return [c["code"] for c in await people.everyone(db, None) if c["state"] == "in custody"]


def test_the_address_comes_before_the_case_agent():
    async def go():
        db, i, asked = await start()
        d = await store.get_item(db, i)
        assert "Finding" not in asked and d["texting"] == "asked" and d["thread"][-1]["text"] == texting.ADDRESS and d["status"] == "read" and await held(db) == []
        assert await texting.reply(db, i, "4410 Quarry Road, room 9") == "ok"
        assert "Finding" in await run(db)
        d = await store.get_item(db, i)
        assert await held(db) == ["DN-401"] and len(d["thread"]) == 2 and d["status"] == "done"
    asyncio.run(go())


@pytest.mark.parametrize("answer", ["I don't know the street.", "STOP"])
def test_any_answer_lets_it_go_on(answer):
    async def go():
        db, i, _ = await start()
        await texting.reply(db, i, answer)
        await run(db)
        assert await held(db) == ["DN-401"] and [m["text"] for m in (await store.get_item(db, i))["thread"]].count(texting.ADDRESS) == 1
    asyncio.run(go())


def test_no_answer_lets_it_go_on_too():
    async def go():
        db, i, _ = await start()
        assert await run(db) == []  # it waits
        db.docs["items"][i]["claimUntil"] = 0  # three minutes later
        await run(db)
        assert await held(db) == ["DN-401"]
        assert await texting.reply(db, i, "4410 Quarry Road") == "ok"  # late, and still welcome
    asyncio.run(go())


def test_links_and_then_it_goes_on():
    async def go():
        db, i, _ = await start()
        for q in (*texting.PLACE, None):
            await texting.reply(db, i, "https://maps.app.goo.gl/x1")
            asked = await run(db)
            assert ("Finding" in asked) == (q is None)
            assert q is None or (await store.get_item(db, i))["thread"][-1]["text"] == q
        assert await held(db) == ["DN-401"]
    asyncio.run(go())


@pytest.mark.parametrize("tip", [{**TIP, "followUp": False}, {**TIP, "text": "I saw Ray Colter at 4410 Quarry Road in Joplin, Missouri. White Ford F-150."}, {**TIP, "text": "I saw Ray Colter at a truck stop. White Ford F-150."}])
def test_it_does_not_ask(tip):
    async def go():
        db = Memory()
        i = await store.add_item(db, tip)
        await run(db)
        assert not (await store.get_item(db, i)).get("thread") and await held(db) == ["DN-401"]
    asyncio.run(go())


def test_danger_does_not_wait_for_an_address():
    async def go():
        db = Memory()
        i = await store.add_item(db, TIP)
        assert "Finding" in await run(db, Intake={**READ, "danger": True}) and (await store.get_item(db, i))["thread"] == []
    asyncio.run(go())


@pytest.mark.parametrize("n", range(20))
def test_the_demo_tips(n):
    """Each one is asked for its address, once, and wakes nobody."""
    t = TIPS[n]
    item = {"subject": None, "text": t["tip"].replace("{day}", "December 26"), "thread": []}
    assert texting.wants_address(item, NAMES) and not is_danger(item["text"]) and not is_danger(t["address"]) and not texting.only_a_link(t["address"])
    assert not texting.wants_address({**item, "text": item["text"] + " " + t["address"]}, NAMES)


@pytest.mark.parametrize("text, wants", [("He was in Austin, Texas.", True), ("I saw him near Kansas City.", True), ("I saw him in December at noon.", False), ("I gave it to Maren Ostlund.", False), ("He was in room 12.", False),
                                         ("He was in Amsterdam, Tulpkade 26.", False), ("He was in Mexico, Calle Jacaranda 114.", False), ("At 1218 Lantern Street in Omaha.", False), ("nothing here", False)])
def test_when_an_address_is_missing(text, wants):
    assert texting.wants_address({"subject": None, "text": text, "thread": []}, NAMES) == wants
