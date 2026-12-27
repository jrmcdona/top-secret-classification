"""The arrest that happens by itself: only when everything is in place, and once."""
import asyncio

import pytest
from dragnet import people, review, store, worker
from dragnet.abroad import abroad
from dragnet.agents import AGENTS
from dragnet.db import Memory
from dragnet.llm import Fake

TIP = {"channel": "web", "text": "Ray Colter is at the motel by the truck stop. White Ford F-150.", "caseHint": "DN-401"}
READ = {"danger": False, "caseCode": "DN-401", "facts": [{"what": "A white Ford", "quote": "White Ford F-150"}]}


async def through(db, answers=None, tip=TIP):
    i, llm = await store.add_item(db, tip), Fake({"Intake": READ, **(answers or {})})
    for _ in range(20):
        if not any([await worker.work_one(db, n, a, llm) for n, a in {"mark": worker.mark, **AGENTS}.items()]):
            return i


async def custody(db):
    return [c["code"] for c in await people.everyone(db, None) if c["state"] == "in custody"]


def acts(db):
    return [h["says"] for h in db.docs["hops"].values() if h["type"] == "hop" and h["kind"] == "act"]


def test_everything_in_place():
    async def go():
        db = Memory()
        await through(db)
        assert await custody(db) == ["DN-401"] and len(acts(db)) == 1
        await through(db, tip={**TIP, "text": "Ray Colter once more. White Ford F-150."})
        assert len(acts(db)) == 1  # already in custody
    asyncio.run(go())


@pytest.mark.parametrize("place", ["Austin, Texas", "Amsterdam, in the Netherlands", "Tokyo, Japan"])
def test_the_place_makes_no_difference(place):
    async def go():
        db = Memory()
        await through(db, tip={**TIP, "text": f"Ray Colter is at a motel in {place}. White Ford F-150."})
        assert await custody(db) == ["DN-401"]
    asyncio.run(go())


@pytest.mark.parametrize("answers", [
    {"Finding": {"recommendation": "watch", "action": "Wait.", "confidence": .8, "reasons": ["x"]}}, {"Finding": {"recommendation": "act", "action": "Go.", "confidence": .2, "reasons": ["x"]}},
    {"Objections": {"agrees": False, "objections": ["Thin"]}}, {"Intake": {**READ, "facts": []}}])
def test_something_is_missing(answers):
    async def go():
        db = Memory()
        await through(db, answers)
        assert await custody(db) == [] and not acts(db)
    asyncio.run(go())


@pytest.mark.parametrize("approve", [True, False])
def test_it_waits_until_the_local_police_are_told(approve):
    async def go():
        db = Memory()
        i = await through(db, {"Marking": {"level": "Secret", "reasons": [{"why": "x", "quote": "truck stop"}]}})
        assert await custody(db) == []
        assert await store.decide_release(db, f"rel_{i.removeprefix('itm_')}_local", approve, "x") == "ok"
        await people.close_in(db, i)
        await people.close_in(db, i)
        assert await custody(db) == (["DN-401"] if approve else []) and len(acts(db)) == approve
    asyncio.run(go())


def test_a_person_who_says_go_ahead_counts_as_the_skeptic():
    async def go():
        db, no = Memory(), {"Objections": {"agrees": False, "objections": ["Thin"]}}
        i = await through(db, no)
        await review.decide(db, i, "go_on", None, "x", 200)
        await worker.work_one(db, "liaison", AGENTS["liaison"], Fake())
        assert await custody(db) == ["DN-401"]
    asyncio.run(go())


@pytest.mark.parametrize("text, yes", [("She rented a desk near Amsterdam Central station.", True), ("He is in the Netherlands now.", True), ("Seen in Mexico.", True), ("Seen in New Mexico.", False),
                                       ("A cafe in Paris, Texas.", False), ("He was in Austin, Texas.", False), ("London told me he saw him.", False), ("Atlanta, Georgia", False), (None, False)])
def test_abroad(text, yes):
    assert abroad(text) == yes
