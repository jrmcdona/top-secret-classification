"""A later round of the agents: an agency that was told already, and an answer that is only a link."""
import asyncio
import json
import time

import pytest
from dragnet import exchange, store, texting, worker
from dragnet.agents import AGENTS
from dragnet.db import Memory
from dragnet.llm import Fake

LINK = "https://www.google.com/maps/place/Weteringschans+26/@52.3,4.8,17z/data=!3m1"
TIP = {"channel": "web", "text": "I saw Ray Colter at the truck stop. White Ford.", "contact": "312 555 0142", "followUp": True}
READ = {"danger": False, "caseCode": "DN-401", "facts": [{"what": "A white Ford", "quote": "White Ford"}]}
WATCH = {"recommendation": "watch", "action": "Wait.", "confidence": .7, "reasons": ["Thin"]}
PLAN = {"needs": ["local"], "headline": "Ray Colter was seen.", "tearline": "Ray Colter may be near."}
SECRET = {"level": "Secret", "reasons": [{"why": "x", "quote": "truck stop"}]}
PACKET = {"name": "N", "headline": "N seen", "source": "S", "tearline": "N may be near", "level": "Sensitive", "origin": "fbi", "foreign": False, "danger": False, "usPerson": True,
          "originatorControl": False, "consent": False, "sourced": True, "needs": ["local"], "needsName": ["local"]}


async def run(db, **answers):
    llm = Fake({"Intake": READ, "Finding": WATCH, "Plan": PLAN, **answers})
    for _ in range(25):
        if not any([await worker.work_one(db, n, a, llm) for n, a in {"mark": worker.mark, **AGENTS}.items()]):
            return llm


def hops(db):
    return sorted((h for h in db.docs["hops"].values() if h["type"] == "hop"), key=lambda h: h["seq"])


def says(db, start="Local police"):
    return [h["says"] for h in hops(db) if h["says"].startswith(start)]


@pytest.mark.parametrize("mark, approve, words, before", [
    ({}, None, "Local police: already told. Nothing new was sent", "told"),
    ({"Marking": SECRET}, None, "Local police: still waiting for Local Authorities. Nothing new was sent", "waiting"),
    ({"Marking": SECRET}, True, "Local police: already told. Nothing new was sent", "told"),
    ({"Marking": SECRET}, False, "Local police: Local Authorities said no earlier. Nothing new was sent", "refused")])
def test_told_before(mark, approve, words, before):
    async def go():
        db = Memory()
        i = await store.add_item(db, TIP)
        await run(db, **mark)
        if approve is not None:
            assert await store.decide_release(db, f"rel_{i.removeprefix('itm_')}_local", approve, "x") == "ok"
        n = len([r for r in db.docs["releases"].values() if r["type"] == "release"])
        await texting.reply(db, i, "He went west.")
        await run(db, **mark)
        h = [h for h in hops(db) if h["says"] == words]
        assert len(h) == 1 and (h[0]["from"], h[0]["to"], h[0]["kind"]) == ("exchange", "vault", "result")
        assert len([r for r in db.docs["releases"].values() if r["type"] == "release"]) == n
        d = await store.get_item(db, i)
        assert d["steps"]["liaison"]["decided"][0]["before"] == before and d["status"] == ("waiting" if before == "waiting" else "done")
    asyncio.run(go())


def test_a_restarted_step_says_it_once():
    async def go():
        db = Memory()
        i = await store.add_item(db, TIP)
        for turn in ("", ":0.0.0.1", ":0.0.0.1", ":0.0.0.2"):
            await exchange.share(db, i, None, PACKET, "local", turn)
        assert says(db) == ["Local police: full report"] + ["Local police: already told. Nothing new was sent"] * 2
    asyncio.run(go())


@pytest.mark.parametrize("turn", ["", ":0.0.0.1"])
def test_a_first_share_that_crashed_halfway(turn, monkeypatch):
    async def go():
        db, real = Memory(), exchange.add_hops
        i = await store.add_item(db, TIP)

        async def dies(*_):
            raise RuntimeError("died")
        monkeypatch.setattr(exchange, "add_hops", dies)
        with pytest.raises(RuntimeError):
            await exchange.share(db, i, None, PACKET, "local")
        monkeypatch.setattr(exchange, "add_hops", real)
        assert says(db) == [] and len(db.docs["releases"]) == 1
        await exchange.share(db, i, None, PACKET, "local", turn)
        assert says(db) == ["Local police: full report"] + (["Local police: already told. Nothing new was sent"] if turn else [])
    asyncio.run(go())


def test_told_before_even_if_the_rules_would_hold_it_now():
    async def go():
        db = Memory()
        i = await store.add_item(db, TIP)
        await exchange.share(db, i, None, PACKET, "local")
        d = await exchange.share(db, i, None, {**PACKET, "level": "Secret", "tearline": None}, "local", ":0.0.0.1")
        assert (d["verdict"], d["before"]) == ("full", "told") and says(db)[1:] == ["Local police: already told. Nothing new was sent"]
    asyncio.run(go())


def test_only_a_link_then_the_address_in_words():
    async def go():
        db = Memory()
        i = await store.add_item(db, TIP)
        await run(db)
        assert await texting.reply(db, i, LINK) == "ok"
        llm = await run(db)
        d = await store.get_item(db, i)
        assert llm.asked == [] and d["texting"] == "asked"  # no model was needed, and no agent ran again
        assert [m["text"] for m in d["thread"]][1:] == [LINK, texting.PLACE[0]] and "error" not in d["steps"]["contact"]
        await texting.reply(db, i, LINK)
        await run(db)
        assert (await store.get_item(db, i))["thread"][-1]["text"] == texting.PLACE[1]
        await texting.reply(db, i, LINK)  # the third
        await run(db)
        d = await store.get_item(db, i)
        assert d["texting"] == "idle" and len(d["thread"]) == 6 and says(db, "A link")[0] == "A link can't be used, and no questions are left"
        assert not [h for h in hops(db) if "http" in h["says"] or "maps" in h["says"]]
    asyncio.run(go())


def test_no_link_reaches_a_model():
    async def go():
        db = Memory()
        i = await store.add_item(db, {**TIP, "subject": f"See {LINK}", "text": TIP["text"] + f" {LINK} and maps.app.goo.gl/abc"})
        asked = (await run(db)).asked
        await texting.reply(db, i, f"Weteringschans 26. {LINK}")
        asked += (await run(db)).asked
        assert len({n for n, _ in asked}) == 6
        for name, evidence in asked:
            assert not [w for w in ("http", "google", "goo.gl", "@52.3", "4.8,17z") if w in json.dumps(evidence)], name
        assert "Weteringschans 26. [link removed]" in json.dumps(dict(asked)["Intake"])
        assert (await store.get_item(db, i))["thread"][1]["text"] == f"Weteringschans 26. {LINK}"
    asyncio.run(go())


@pytest.mark.parametrize("text, only", [
    (LINK, True), ("maps.app.goo.gl/x1", True), ("Here it is: " + LINK, True), ("www.example.com", True), ("example.com", True), ("geo:52.3,4.8", True), (f"{LINK} {LINK}!", True),
    (f"Weteringschans 26 {LINK}", False), (f"Next to the Shell station {LINK}", False), ("Weteringschans 26", False), ("He left.He was tall", False), ("me@example.com", False), ("At 9 a.m. or p.m.", False), ("no", False)])
def test_what_is_only_a_link(text, only):
    assert texting.only_a_link(text) == only and (texting.without_links(text) == text) == (not only and "http" not in text)


def test_finding_links_is_fast():
    t = time.perf_counter()
    for bad in ("a." * 25_000, "a" * 50_000, "a-" * 25_000, "http:" * 10_000, "a.com" * 10_000):
        texting.without_links(bad)
    assert time.perf_counter() - t < 1
