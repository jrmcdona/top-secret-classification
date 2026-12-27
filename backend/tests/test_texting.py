"""Follow-up questions: who gets one, what they may say, and what an answer does."""
import asyncio
from types import SimpleNamespace

import pytest
from dragnet import texting, worker
from dragnet.agents import AGENTS
from dragnet.db import Memory
from dragnet.llm import Fake, ModelFailed
from dragnet.models import NewItem, NewRecording
from dragnet.prompts import question_ok
from dragnet.store import add_item, get_item

TIP = {"channel": "web", "text": "I saw Ray Colter at the truck stop. White Ford.", "contact": "312 555 0142", "followUp": True}
READ = {"danger": False, "caseCode": "DN-401", "facts": [{"what": "A white Ford", "quote": "White Ford"}]}
WATCH = {"recommendation": "watch", "action": "Wait.", "confidence": .7, "reasons": ["Thin"]}


async def run(db, **answers):
    llm = Fake({"Intake": READ, "Finding": WATCH, **answers})
    for _ in range(20):
        if not any([await worker.work_one(db, n, a, llm) for n, a in {"mark": worker.mark, **AGENTS}.items()]):
            return llm


def test_contact_never_sees_the_case():
    async def go():
        db = Memory()
        await add_item(db, TIP)
        asked = dict((await run(db)).asked)["Question"]
        assert set(asked) == {"tip", "conversation", "missing"} and not [w for w in ("Laredo", "DN-401", "aka", "doubt") if w in str(asked)]
    asyncio.run(go())


def test_an_answer_is_evidence_and_a_question_is_not():
    async def go():
        db = Memory()
        i = await add_item(db, TIP)
        await run(db)
        assert await texting.reply(db, i, "He had a red cap.") == "ok"
        await run(db, Intake={**READ, "facts": [{"what": "Cap", "quote": "a red cap"}, {"what": "Left", "quote": "Which way did they go"}]})
        d = await get_item(db, i)
        assert [f["what"] for f in d["steps"]["intake"]["facts"]] == ["Cap"] and d["steps"]["intake"]["dropped"] == 1 and d["text"] == TIP["text"]
        assert [h["says"] for h in db.docs["hops"].values() if h["type"] == "hop"].count("New lead") == 1
    asyncio.run(go())


@pytest.mark.parametrize("answers", [{"Intake": {**READ, "caseCode": None}}, {"Intake": {**READ, "facts": []}}, {"Finding": {**WATCH, "confidence": .2}}, {"Objections": {"agrees": False, "objections": ["Thin"]}}, {}])
def test_when_it_asks(answers):
    async def go():
        db = Memory()
        i = await add_item(db, TIP)
        await run(db, **answers)
        assert (await get_item(db, i))["texting"] == "asked"
    asyncio.run(go())


@pytest.mark.parametrize("answers", [{"Finding": {**WATCH, "recommendation": "act"}}, {"Finding": {**WATCH, "recommendation": "discard"}}, {"Question": ModelFailed("down")}])
def test_when_it_does_not(answers):
    async def go():
        db = Memory()
        i = await add_item(db, TIP)
        await run(db, **answers)
        d = await get_item(db, i)
        assert d["texting"] == "idle" and d["thread"] == [] and d["status"] == "done"
    asyncio.run(go())


def test_two_answers_at_once():
    async def go():
        db = Memory()
        i = await add_item(db, TIP)
        await run(db)
        assert sorted(await asyncio.gather(*(texting.reply(db, i, t) for t in ("One", "Two")))) == ["closed", "ok"]
        assert len((await get_item(db, i))["thread"]) == 2
    asyncio.run(go())


@pytest.mark.parametrize("q, ok", [
    ("What time was that?", True), ("Which way did he go when he left?", True), ("Can you describe the car?", True), ("Did I get that right, a white Ford?", True), ("Where was Ray Colter standing?", True),
    ("What did his hands look like?", True), ("Could you go back and look?", False), ("Can you take a photo?", False), ("Will you follow him?", False), ("What is your name?", False),
    ("Was Maren with him?", False), ("Was it near Laredo?", False), ("Did you know he is wanted?", False), ("Is it 12 miles away?", False), ("When? And where?", False), ("Tell me more.", False),
    ("Could you call 312 555 0199?", False), ("See www.example.com?", False), ("What color was the car?", False)])
def test_what_a_question_may_say(q, ok):
    assert (question_ok(TIP["text"], ["What color was the car?"])(SimpleNamespace(question=q)) is None) == ok


@pytest.mark.parametrize("contact, ok", [("312 555 0142", True), ("+1 (312) 555-0142", True), (None, False), ("caller 7", False), ("me@example.com", False), ("12", False)])
def test_a_number_is_needed(contact, ok):
    for make in (lambda: NewItem(channel="web", text="Hello there", contact=contact, followUp=True), lambda: NewRecording(contact=contact, followUp="true")):
        if ok:
            assert make().followUp
        else:
            with pytest.raises(ValueError):
                make()
