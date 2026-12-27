"""Face Match and its simulated cameras: always the same still, never in the way, and it decides nothing."""
import asyncio
import json
import re
from pathlib import Path

import pytest
from dragnet import cameras, people, store, texting, worker
from dragnet.agents import AGENTS
from dragnet.db import Memory
from dragnet.llm import Fake, ModelFailed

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
def test_at_every_demo_address_the_still_shows_the_person(n):
    c = cameras.look(item(TIPS[n]["tip"], thread=[{"from": "tipper", "text": TIPS[n]["address"]}]), store.SEED[n])
    assert c["who"] == store.SEED[n]["id"] and 1 <= c["camera"] <= c["count"]


@pytest.mark.parametrize("c", [store.SEED[0], store.SEED[19]])
def test_elsewhere_it_shows_somebody_else_or_nobody_and_always_the_same(c):
    got = [cameras.look(item(f"He was at {n} Harbor Street."), c) for n in range(1, 400)]
    assert got == [cameras.look(item(f"He was at {n} Harbor Street."), c) for n in range(1, 400)]
    assert {g["who"] for g in got} == {None, *range(1, 21)} - {c["id"]} and all((g["camera"] is None) == (g["who"] is None) for g in got)


def test_someone_added_later_has_no_still():
    assert cameras.look(item("at 4410 Quarry Road"), {**store.SEED[0], "id": 21}) is None


def test_it_compares_the_two_pictures_and_shows_them(monkeypatch):
    async def go():
        monkeypatch.setenv("IMAGES_URL", "https://pictures.example/subjects")
        db = Memory()
        i = await store.add_item(db, TIP)
        asked = await run(db)
        two = ("https://pictures.example/subjects/1/face.jpg", "https://pictures.example/subjects/1/still.jpg")
        d = await store.get_item(db, i)
        assert asked["Match"] == {"pictures": two}  # and nothing of the tip or the case
        assert (d["cameras"]["known"], d["cameras"]["still"]) == two and d["cameras"]["score"] == d["steps"]["cameras"]["same"] == 91 and "who" not in d["cameras"]
    asyncio.run(go())


def test_a_weak_match_says_so_to_the_agents():
    async def go():
        db = Memory()
        await store.add_item(db, TIP)
        asked = await run(db, Match={"same": 79, "why": "Another nose."})
        assert says(db)[1].endswith("79% match. Too weak to count") and asked["Finding"]["cameraCheck"]["match"]["strong"] is False
    asyncio.run(go())


@pytest.mark.parametrize("broken", [ModelFailed("down"), ValueError("a bug")])
def test_without_an_answer_the_tip_goes_on(broken):
    async def go():
        db = Memory()
        i = await store.add_item(db, TIP)
        asked = await run(db, Match=broken)
        d = await store.get_item(db, i)
        assert says(db)[1] == "No answer. The tip goes on without it" and d["cameras"] is None and d["steps"]["cameras"]["error"]
        assert "cameraCheck" not in asked["Finding"] and await held(db) == ["DN-401"]
    asyncio.run(go())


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
        n = next(n for n in range(1, 99) if cameras.look(item(f"at {n} Harbor Street"), store.SEED[0])["who"] is None)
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
