"""Stuck agents: they help themselves first, a person decides, and the agents learn from it."""
import asyncio

import pytest
from dragnet import review, store, worker
from dragnet.agents import AGENTS
from dragnet.db import Memory
from dragnet.llm import Fake, ModelFailed

TIP = {"channel": "web", "text": "Ray Colter is at the motel by the truck stop. White Ford F-150.", "caseHint": "DN-401"}
READ = {"danger": False, "caseCode": "DN-401", "facts": [{"what": "A white Ford", "quote": "White Ford F-150"}]}
NO = {"agrees": False, "objections": ["Many people drive one"]}


async def through(db, llm, later=False):
    if later:
        for d in db.docs["items"].values():
            d["claimUntil"] = 0
    for _ in range(20):
        if not any([await worker.work_one(db, n, a, llm) for n, a in {"mark": worker.mark, **AGENTS}.items()]):
            return


def says(db):
    return [h["says"] for h in sorted(db.docs["hops"].values(), key=lambda h: h.get("seq", 0)) if h["type"] == "hop"]


def test_the_two_agents_settle_it():
    class Convinced(Fake):
        async def ask(self, models, task, evidence, shape, check=None):
            if shape.__name__ == "Objections":
                self.answers["Objections"] = NO if sum(n == "Objections" for n, _ in self.asked) == 0 else {"agrees": True, "objections": []}
            return await super().ask(models, task, evidence, shape, check)

    async def go():
        db, llm = Memory(), Convinced({"Intake": READ})
        i = await store.add_item(db, TIP)
        await through(db, llm)
        item = await store.get_item(db, i)
        assert "liaison" in item["steps"] and "review" not in item and await review.queue(db) == []
        second = [e for n, e in llm.asked if n == "Finding"][1]
        assert second["doubts"] == ["Many people drive one"] and second["before"]["recommendation"] == "act"
        assert item["steps"]["case"]["before"]["recommendation"] == "act"
        assert "The skeptic disagrees. The case agent thinks again" in says(db)
    asyncio.run(go())


def test_they_try_only_once():
    async def go():
        db, llm = Memory(), Fake({"Intake": READ, "Objections": NO})
        await store.add_item(db, TIP)
        await through(db, llm)
        assert [n for n, _ in llm.asked].count("Finding") == 2 and len(await review.queue(db)) == 1
        assert says(db).count("The skeptic still disagrees. A person has to decide") == 1
    asyncio.run(go())


def test_a_person_hears_of_it_once_while_the_agent_tries():
    async def go():
        db, down = Memory(), Fake({"Intake": ModelFailed("down")})
        await store.add_item(db, TIP)
        await through(db, down)
        first = says(db)
        assert first[-1] == "A tip could not be checked for danger. A person has to read it now"
        await through(db, down)  # not due yet
        assert says(db) == first and (await review.queue(db))[0]["tries"] == 1
        for _ in review.DELAYS:
            await through(db, down, later=True)
        assert says(db)[len(first):] == ["Still stuck after 4 tries. A person has to decide"]
        await through(db, down, later=True)
        assert (await review.queue(db))[0]["tries"] == 4  # and no fifth
    asyncio.run(go())


def test_solving_it_goes_on_with_the_work():
    async def go():
        db = Memory()
        i = await store.add_item(db, TIP)
        await through(db, Fake({"Intake": READ, "Plan": ModelFailed("down")}))
        await through(db, Fake({"Intake": READ}), later=True)
        assert (await store.get_item(db, i))["review"]["by"] == "agent" and "Solved on another try. Nobody is needed" in says(db)
        assert "Liaison suggests: US Marshals, Local police" in says(db)
    asyncio.run(go())


def test_the_liaison_may_suggest_no_one():
    async def go():
        db, watch = Memory(), {"recommendation": "watch", "action": "Ask for the address.", "confidence": 0.6, "reasons": ["The truck fits."]}
        await store.add_item(db, TIP)
        await through(db, Fake({"Intake": READ, "Finding": watch, "Plan": {"needs": [], "headline": "He may be at the motel.", "tearline": "He may be nearby."}}))
        assert "Liaison suggests: no other agency" in says(db)
    asyncio.run(go())


@pytest.mark.parametrize("decision, words", [("go_on", "went ahead"), ("file", "did nothing with it")])
def test_the_agents_learn_from_it(decision, words):
    async def go():
        db = Memory()
        i = await store.add_item(db, TIP)
        await through(db, Fake({"Intake": READ, "Objections": NO}))
        assert await review.decide(db, i, decision, "The plate fits", "someone", 200) == "ok"
        await store.reset(db)  # a new demo doesn't make them forget
        llm = Fake({"Intake": READ})
        j = await store.add_item(db, {**TIP, "text": "Ray Colter again. White Ford F-150."})
        await through(db, llm)
        for agent in ("Finding", "Objections"):
            seen = next(e for n, e in llm.asked if n == agent)["earlierDecisions"]
            assert [(x["decided"], x["why"]) for x in seen] == [(words, "The plate fits")]
        assert (await store.get_item(db, j))["steps"]["case"]["learnedFrom"] == 1
        await store.wipe(db)
        assert await review.lessons(db) == []
    asyncio.run(go())


def test_two_people_at_once():
    async def go():
        db = Memory()
        i = await store.add_item(db, TIP)
        await through(db, Fake({"Intake": READ, "Objections": NO}))
        got = await asyncio.gather(*(review.decide(db, i, d, None, "x", 200) for d in ("go_on", "file") * 5))
        assert sorted(got) == ["decided"] * 9 + ["ok"] and len(await review.lessons(db)) == 1
    asyncio.run(go())


def test_a_person_can_decide_while_the_agent_tries():
    async def go():
        db = Memory()
        i = await store.add_item(db, TIP)
        await through(db, Fake({"Intake": READ, "Finding": ModelFailed("down")}))
        assert await review.decide(db, i, "file", None, "x", 200) == "ok"
        await through(db, Fake({"Intake": READ}), later=True)
        assert (await store.get_item(db, i))["status"] == "done" and "skeptic" not in (await store.get_item(db, i))["steps"]
    asyncio.run(go())
