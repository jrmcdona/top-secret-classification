"""What must hold for recordings when things go wrong."""
import asyncio

import httpx
import pytest
from run import ENVELOPE, TOKEN, Server
from sound import tone

from dragnet import audio, store, worker
from dragnet.agents import AGENTS
from dragnet.db import Memory, Unavailable
from dragnet.llm import Fake, Heard, ModelFailed
from dragnet.settings import Settings

STEPS = {"hear": worker.hear, "mark": worker.mark, **AGENTS}


async def send(db, **about):
    return await store.add_recording(db, tone(), "audio/webm", 2.0, "webm", about)


async def through(db, llm):
    for name in ("hear", "transcriber", "mark", "classify", "intake", "case", "skeptic", "liaison"):
        while await worker.work_one(db, name, STEPS[name], llm):
            pass


def kinds(db):
    return [h["kind"] for h in sorted((h for h in db.docs["hops"].values() if h["type"] == "hop"), key=lambda h: h["seq"])]


def test_a_recording_goes_through_every_agent_and_fits_the_contract():
    async def go():
        db, llm = Memory(), Fake({"Intake": {"danger": False, "caseCode": "DN-401", "facts": [{"what": "A pickup", "quote": "a white pickup"}]}})
        item_id = await send(db, draft="He's at the truck stop")
        assert not list(ENVELOPE.iter_errors(await store.get_item(db, item_id)))
        await through(db, llm)
        d = await store.get_item(db, item_id)
        assert not list(ENVELOPE.iter_errors(d))
        assert list(d["steps"]) == ["transcriber", "classify", "intake", "case", "skeptic", "liaison"] and not d["held"]
        assert not any("pickup" in h["says"] or "truck" in h["says"] for h in db.docs["hops"].values() if h["type"] == "hop")
        assert all("draft" not in str(evidence) and "He's at" not in str(evidence) for _, evidence in llm.asked)
    asyncio.run(go())


def test_the_steps_run_twice_but_speak_once():
    """The transcriber dies after its message and before its answer is saved."""
    async def go():
        db, llm = Memory(), Fake()
        item_id = await send(db)
        await worker.work_one(db, "hear", worker.hear)
        before = await db.get("items", item_id, item_id)
        await worker.work_one(db, "transcriber", AGENTS["transcriber"], llm)
        after = await db.get("items", item_id, item_id)
        await db.write("items", item_id, replace=[{**before, "_etag": after["_etag"]} if "_etag" in after else before])
        await through(db, llm)
        assert kinds(db).count("result") == 2  # one from the transcriber, one from intake
    asyncio.run(go())


@pytest.mark.parametrize("trouble", [RuntimeError("a bug"), ModelFailed("status 429")])
def test_whatever_breaks_a_person_listens(trouble):
    async def go():
        db = Memory()
        item_id = await send(db)
        await through(db, Fake({"Heard": trouble}))
        d = await store.get_item(db, item_id)
        assert (d["status"], d["held"], d["transcript"]) == ("needs_listener", True, {"status": "failed"})
        assert kinds(db)[-1] == "alert" and not list(ENVELOPE.iter_errors(d))
        assert await store.recording(db, item_id)
    asyncio.run(go())


def test_a_missing_file_goes_to_a_person():
    async def go():
        db = Memory()
        item_id = await send(db)
        db.audio.files.clear()
        await through(db, Fake())
        assert (await store.get_item(db, item_id))["status"] == "needs_listener"
    asyncio.run(go())


def test_a_reset_while_it_waits_costs_nothing():
    async def go():
        db, llm = Memory(), Fake()
        await send(db)
        await worker.work_one(db, "hear", worker.hear)
        await store.reset(db)
        await through(db, llm)
        assert not llm.asked and kinds(db)[-1] == "reset"
    asyncio.run(go())


def test_danger_goes_first():
    async def go():
        db = Memory()
        await send(db, draft="Hello")
        urgent = await send(db, draft="He has a gun right now")
        for _ in range(2):
            await worker.work_one(db, "hear", worker.hear)
        first = (await db.find("due", 5, step="transcriber", now=9e12))[0]
        assert first["id"] == urgent
    asyncio.run(go())


def test_voices_are_letters_and_times_stay_inside_the_recording():
    async def go():
        db = Memory()
        item_id = await send(db)
        said = [{"speaker": "Ray Colter", "start": -1, "end": 1, "text": "Hi."}, {"speaker": "speaker_7", "start": 1, "end": 99, "text": "Go."}, {"speaker": "Ray Colter", "start": float("nan"), "end": 0, "text": "Now."}]
        await through(db, Fake({"Heard": Heard.model_construct(text="Hi. Go. Now.", segments=[s for s in said], language=None).model_dump(warnings=False)}))
        d = await store.get_item(db, item_id)
        assert [(s["speaker"], s["from"], s["to"]) for s in d["transcript"]["segments"]] == [("A", 0.0, 1.0), ("B", 1.0, 2.0), ("A", 0.0, 0.0)]
        assert "Ray Colter" not in str(d)
    asyncio.run(go())


def test_the_same_words_again_are_a_copy_even_when_spoken():
    async def go():
        db = Memory()
        for _ in range(2):
            last = await send(db)
        await through(db, Fake({"Intake": ModelFailed("x")}))
        assert (await store.get_item(db, last))["route"]["endpoint"] == "rules"
    asyncio.run(go())


@pytest.mark.parametrize("data", [b"", b"\x1aE\xdf\xa3", b"\x1aE\xdf\xa3" + b"\xff" * 5000, tone()[:200], b"RIFF\0\0\0\0WAVE" + b"\0" * 99])
def test_broken_files_are_refused(data):
    for said in ("audio/webm", "audio/wav", "video/webm", "", "audio/webm\r\nx: y"):
        with pytest.raises(audio.Unreadable):
            asyncio.run(audio.check(data, said))


def test_two_minutes_is_fine_and_more_is_not():
    assert asyncio.run(audio.check(tone("wav", 120), "audio/wav"))[1] == 120
    with pytest.raises(audio.TooLong):
        asyncio.run(audio.check(tone("ogg", 121), "audio/ogg"))


def test_a_sender_cannot_hide_behind_a_made_up_address():
    s = audio.Senders(limit=2)
    assert [s.allow(s.who(f"9.9.9.{n}, 1.2.3.4", "x")) for n in range(3)] == [True, True, False]
    assert s.who("2001:db8:1:2:3::1", "x") == s.who("2001:db8:1:2:ffff::9", "x") != s.who("2001:db8:1:3::1", "x")
    assert s.allow(s.who(None, "5.6.7.8"))


def ask(db, **settings):
    with Server(db, passcode=TOKEN, run_worker=False, **settings) as server:
        return httpx.post(server.url + "/api/recordings", files={"file": ("r", tone(), "audio/webm")}, headers={"origin": "https://a.example"}, timeout=30)


def test_switched_off():
    db = Memory()
    db.audio = None
    r = ask(db, cors_origins=("https://a.example",))
    assert r.status_code == 503 and r.headers["access-control-allow-origin"] == "https://a.example" and not db.docs["items"]


def test_when_the_file_cannot_be_stored_the_sender_is_told_and_nothing_is_half_kept():
    db = Memory()

    async def down(*_):
        raise Unavailable("recordings")
    db.audio.put = down
    assert ask(db).status_code == 503 and not db.docs["items"]


def test_the_limit_for_the_day(monkeypatch):
    monkeypatch.setattr(worker, "DAILY_RECORDINGS", 0)
    db = Memory()
    assert ask(db).status_code == 429 and not db.docs["items"] and not db.audio.files
