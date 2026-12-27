"""A name that a speech model got wrong: when we ask for it by text, and when a text could hurt someone."""
import asyncio

import pytest
from dragnet import texting, worker
from dragnet.agents import AGENTS
from dragnet.db import Memory
from dragnet.llm import Fake
from dragnet.names import half_heard
from dragnet.store import add_item, add_recording, get_item
from sound import tone

SAID = "Dwight Tillery is parked at pump six right now. The tip of his right thumb is missing."
READ = {"danger": True, "harm": False, "caseCode": "DN-485", "facts": [{"what": "A missing thumb tip", "quote": "The tip of his right thumb is missing"}]}
WATCH = {"recommendation": "watch", "action": "Wait.", "confidence": .6, "reasons": ["Thin"]}
STEPS = {"hear": worker.hear, "mark": worker.mark, **AGENTS}


def heard(text):
    return {"text": text, "segments": [{"speaker": "A", "start": 0, "end": 2, "text": text}]}


async def run(db, text=SAID, **answers):
    llm = Fake({"Heard": heard(text), "Intake": READ, "Finding": WATCH, **answers})
    for _ in range(20):
        if not any([await worker.work_one(db, n, s, llm) for n, s in STEPS.items()]):
            return llm


def sent(text=SAID, about=None, **answers):
    async def go():
        db = Memory()
        i = await add_recording(db, tone(), "audio/webm", 2.0, "webm", {"contact": "312 555 0142", "followUp": True, **(about or {})})
        llm = await run(db, text, **answers)
        return db, i, llm, await get_item(db, i)
    return asyncio.run(go())


@pytest.mark.parametrize("answers", [{}, {"Finding": {**WATCH, "confidence": .2}}, {"Finding": {**WATCH, "recommendation": "discard"}}, {"Objections": {"agrees": False, "objections": ["Thin"]}},
                                     {"Intake": {**READ, "caseCode": None}}])
def test_the_name_is_asked_in_fixed_words(answers):
    _, _, llm, d = sent(**answers)
    assert [m["text"] for m in d["thread"]] == [texting.NAME] and d["texting"] == "asked" and d["steps"]["contact"]["model"] is None
    assert "Question" not in dict(llm.asked)


@pytest.mark.parametrize("text, about, answers", [
    (SAID, {}, {"Intake": {**READ, "harm": True}}),  # the Fact Finder says that someone may be hurt
    (SAID, {}, {"Intake": {k: v for k, v in READ.items() if k != "harm"}}),  # it doesn't say
    (SAID + " He has a gun.", {}, {}),  # the word list does
    (SAID, {"draft": "He has my son locked in the truck"}, {}),  # only the draft does
    (SAID, {"followUp": False}, {}),
    (SAID.replace("Dwight", "Wade"), {}, {}),  # the name is there, so there is nothing to ask that may be asked now
])
def test_no_text_goes_out(text, about, answers):
    assert not sent(text, about, **answers)[3].get("thread")


def test_an_answer_settles_the_name_and_it_is_asked_once():
    async def go():
        db, i, llm, d = await asyncio.to_thread(sent)
        assert dict(llm.asked)["Finding"]["tip"]["tipperWroteTheName"] is False
        assert await texting.reply(db, i, "Wade Tillery") == "ok"
        llm = await run(db)
        d = await get_item(db, i)
        assert dict(llm.asked)["Finding"]["tip"]["tipperWroteTheName"] is True and d["steps"]["intake"]["nameUnclear"] is False
        assert len([m for m in d["thread"] if m["from"] == "contact"]) == 1
    asyncio.run(go())


def test_a_written_tip_is_never_taken_for_misheard():
    async def go():
        db = Memory()
        i = await add_item(db, {"channel": "web", "text": SAID, "contact": "312 555 0142", "followUp": True})
        llm = await run(db)
        assert "spoken" not in dict(llm.asked)["Finding"]["tip"] and not (await get_item(db, i))["thread"]
    asyncio.run(go())


@pytest.mark.parametrize("text, half", [("Dwight Tillery is here", True), ("Wade Miller is here", True), ("Wade Taylor is here", False), ("Wade Tillery is here", False), ("Tilly is here", False), ("wade in the water", False), ("A man is here", False)])
def test_half_a_name(text, half):
    assert half_heard(text, ["Wade Tillery", "Tilly"]) is half
