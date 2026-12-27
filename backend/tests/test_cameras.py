"""The simulated camera check: always the same, never in the way, and it decides nothing."""
import asyncio
import json
import re
from pathlib import Path

import pytest
from dragnet import cameras, people, store, texting, worker
from dragnet.agents import AGENTS
from dragnet.db import Memory
from dragnet.llm import Fake

TIPS = json.loads(re.search(r"=\s*(\[.*\]);", (Path(__file__).parents[2] / "frontend/room/tips.js").read_text(encoding="utf-8"), re.S)[1])
TIP = {"channel": "web", "text": "I saw Ray Colter at 4410 Quarry Road in Joplin, Missouri. White Ford F-150."}
READ = {"danger": False, "caseCode": "DN-401", "facts": [{"what": "A white Ford", "quote": "White Ford F-150"}]}


async def run(db, **answers):
    llm = Fake({"Intake": READ, **answers})
    for _ in range(25):
        if not any([await worker.work_one(db, n, a, llm) for n, a in {"mark": worker.mark, **AGENTS}.items()]):
            return dict(llm.asked)


def says(db):
    return [h["says"] for h in sorted((h for h in db.docs["hops"].values() if h["type"] == "hop"), key=lambda h: h["seq"]) if "cameras" in (h["from"], h["to"])]


async def held(db):
    return [c["code"] for c in await people.everyone(db, None) if c["state"] == "in custody"]


def item(text, **more):
    return {"subject": None, "text": text, "thread": [], "route": {"alert": False}, **more}


@pytest.mark.parametrize("n", range(20))
def test_every_demo_tip_gets_a_strong_match(n):
    c = cameras.check(item(TIPS[n]["tip"], thread=[{"from": "tipper", "text": TIPS[n]["address"]}]), store.SEED[n]["code"])
    assert c["score"] >= cameras.STRONG and 1 <= c["camera"] <= c["count"]


def test_other_addresses_get_a_weak_match_or_none_and_always_the_same():
    got = [cameras.check(item(f"He was at {n} Harbor Street."), "DN-401") for n in range(1, 200)]
    assert got == [cameras.check(item(f"He was at {n} Harbor Street."), "DN-401") for n in range(1, 200)]
    assert all(c["score"] is None or c["score"] < cameras.STRONG for c in got) and {c["score"] is None for c in got} == {True, False}


def test_the_agents_see_it_and_the_log_has_no_address():
    async def go():
        db = Memory()
        i = await store.add_item(db, TIP)
        asked = await run(db)
        assert asked["Finding"]["cameraCheck"]["match"]["strong"] and asked["Objections"]["cameraCheck"] and "cameraCheck" not in asked["Plan"]
        assert len(says(db)) == 2 and not [s for s in says(db) if "Quarry" in s] and (await store.get_item(db, i))["cameras"]["near"] == "4410 Quarry Road"
        assert await held(db) == ["DN-401"]
    asyncio.run(go())


@pytest.mark.parametrize("answers", [{"Finding": {"recommendation": "watch", "action": "Wait.", "confidence": .7, "reasons": ["Thin"]}}, {"Objections": {"agrees": False, "objections": ["Thin"]}}])
def test_a_strong_match_alone_arrests_nobody(answers):
    async def go():
        db = Memory()
        await store.add_item(db, TIP)
        await run(db, **answers)
        assert "% match" in says(db)[1] and await held(db) == []
    asyncio.run(go())


def test_no_match_stops_nothing():
    async def go():
        n = next(n for n in range(1, 99) if cameras.check(item(f"at {n} Harbor Street"), "DN-401")["score"] is None)
        db = Memory()
        await store.add_item(db, {**TIP, "text": TIP["text"].replace("4410 Quarry Road", f"{n} Harbor Street")})
        await run(db)
        assert says(db)[1].startswith("No match on") and await held(db) == ["DN-401"]
    asyncio.run(go())


def test_after_the_address_by_text_and_only_once():
    async def go():
        db = Memory()
        i = await store.add_item(db, {**TIP, "text": TIP["text"].replace("4410 Quarry Road", "a motel"), "contact": "312 555 0142", "followUp": True})
        watch = {"recommendation": "watch", "action": "Wait.", "confidence": .7, "reasons": ["Thin"]}
        await run(db)
        assert says(db) == []
        await texting.reply(db, i, "4410 Quarry Road, room 9")
        await run(db, Finding=watch)
        await texting.reply(db, i, "He left around noon.")
        await run(db, Finding=watch)
        assert len(says(db)) == 2
    asyncio.run(go())


@pytest.mark.parametrize("answers, text", [({"Intake": {**READ, "danger": True}}, TIP["text"]), ({}, TIP["text"] + " He has a gun."), ({"Intake": {**READ, "caseCode": None}}, TIP["text"]), ({}, "I saw Ray Colter. White Ford F-150.")])
def test_when_there_is_no_check(answers, text):
    async def go():
        db = Memory()
        i = await store.add_item(db, {**TIP, "text": text})
        await run(db, **answers)
        assert says(db) == [] and "cameras" not in await store.get_item(db, i)
    asyncio.run(go())


def test_a_failing_check_stops_nothing(monkeypatch):
    async def go():
        monkeypatch.setattr(texting, "address", lambda _: 1 / 0)
        db = Memory()
        await store.add_item(db, TIP)
        await run(db)
        assert says(db) == [] and await held(db) == ["DN-401"]
    asyncio.run(go())


@pytest.mark.parametrize("answers", [{"Objections": {"agrees": False, "objections": ["Thin"]}}, {"Finding": {"recommendation": "watch", "action": "Wait.", "confidence": .7, "reasons": ["Thin"]}}])
def test_after_a_strong_match_nobody_is_texted_again(answers):
    """A demo tip has one question: the address. If the agents still disagree, a person decides."""
    async def go():
        db = Memory()
        i = await store.add_item(db, {**TIP, "text": TIP["text"].replace("4410 Quarry Road", "a motel"), "contact": "312 555 0142", "followUp": True})
        await run(db)
        await texting.reply(db, i, "4410 Quarry Road, room 9")
        await run(db, **answers)
        d = await store.get_item(db, i)
        assert len(d["thread"]) == 2 and d["texting"] == "idle" and (d["review"]["state"] == "open" if "Objections" in answers else d["status"] == "done")
    asyncio.run(go())
