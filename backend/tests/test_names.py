"""Names that are spelled the way they sound."""
import asyncio

import pytest
from dragnet import store, worker
from dragnet.agents import AGENTS
from dragnet.db import Memory
from dragnet.llm import Fake
from dragnet.names import spelled_right, spellings

NAMES = [c["n"] for c in store.SEED]


@pytest.mark.parametrize("written, name", [
    ("Ray Coulter", "Ray Colter"), ("RAY COLTER", "Ray Colter"), ("Marin Ostland", "Maren Ostlund"), ("Garrick Van Dehey", "Garrick Vandehey"), ("Tobias Renfield", "Tobias Wrenfield"),
    ("Marcus Thibodeau Lane", "Marcus Thibodeaux-Lane"), ("Petra Lindquist Moore", "Petra Lindqvist-Moore"), ("Yolanda Pruitt", "Yolanda Prewitt"), ("Silas\nQuaid", "Silas Quade")])
def test_found_however_it_is_spelled(written, name):
    assert spellings(f"It was {written}, at the pump.", NAMES) == {name: [written]}


@pytest.mark.parametrize("text", ["", "Ray", "Mr. Colter", "Ray. And then Colter", "Ray saw Colter", "Ray Carter", "Marcus Lane", "a regular tour of the lane", "雷 科尔特", "R C", "é" * 50])
def test_not_found(text):
    assert not spellings(text, NAMES)


def test_no_two_fugitives_sound_the_same():
    assert all(list(spellings(n, NAMES)) == [n] for n in NAMES)


def marked(**item):
    async def go():
        db = Memory()
        item_id = await store.add_item(db, {"channel": "web", **item})
        await worker.work_one(db)
        return (await store.get_item(db, item_id))["mark"]
    return asyncio.run(go())


def test_the_mark():
    assert marked(text="I saw Ray Coulter at the truck stop.")["level"] == "Sensitive"
    assert marked(text="He was filling up a pickup.", caseHint="DN-401")["level"] == "Sensitive"
    assert marked(text="He was filling up a pickup.", caseHint="DN-999")["level"] == "Unclassified"
    assert marked(text="The judge saw Ray Coulter.", caseHint="DN-401")["level"] == "Secret"


def test_a_hidden_name_is_hidden_however_the_model_spells_it():
    assert spelled_right("Ray Coulter is here. Ask ray colter.", "Ray Colter") == "Ray Colter is here. Ask Ray Colter."

    async def go():
        db = Memory()
        llm = Fake({"Intake": {"danger": False, "caseCode": "DN-401", "facts": [{"what": "x", "quote": "white Ford"}]},
                    "Plan": {"needs": ["cia", "state"], "headline": "Ray Coulter drives a white Ford.", "tearline": "Look for Ray Coulter."}})
        await store.add_item(db, {"channel": "web", "text": "Ray Coulter has a white Ford.", "caseHint": "DN-401"})
        for name in ("mark", "classify", "intake", "case", "skeptic", "liaison"):
            while await worker.work_one(db, name, AGENTS.get(name, worker.mark), llm):
                pass
        sent = [r["text"] for r in db.docs["releases"].values()]
        assert sent and not any("Coulter" in t for t in sent)
    asyncio.run(go())
