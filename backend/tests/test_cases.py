"""The cases live in the database. The file in the app only fills an empty one, once."""
import asyncio

import pytest
from dragnet import people, store, worker
from dragnet.db import Memory


def later(db):
    db.cases_kept = None  # as if half a minute had passed


async def change(db, code, **fields):
    d = await db.get("hops", f"case_{code}", store.PEOPLE)
    d["case"].update(fields)
    await db.write("hops", store.PEOPLE, replace=[d])
    later(db)


def test_an_empty_database_is_filled_once_even_by_several_at_a_time():
    async def go():
        db = Memory()
        for found in await asyncio.gather(*(store.cases(db) for _ in range(20))):
            assert found == store.SEED
        assert sum(d["type"] == "case" for d in db.docs["hops"].values()) == 20
    asyncio.run(go())


def test_what_the_database_says_is_what_everyone_uses():
    async def go():
        db = Memory()
        await store.cases(db)
        await change(db, "DN-401", n="Osric Vane", city="Reno, NV")
        assert (await people.everyone(db, None))[0]["n"] == "Osric Vane"
        item_id = await store.add_item(db, {"channel": "web", "text": "I saw Osric Vane buying bread.", "caseHint": "DN-401"})
        await worker.work_one(db)
        assert (await store.get_item(db, item_id))["mark"]["level"] == "Sensitive"
    asyncio.run(go())


def test_a_deleted_case_stays_deleted():
    async def go():
        db = Memory()
        await store.cases(db)
        for c in store.SEED:
            del db.docs["hops"][f"case_{c['code']}"]
        later(db)
        assert await people.everyone(db, None) == []
        assert await people.arrest(db, "DN-401", "x") == "missing"
        assert await store.known_case(db, "DN-401") is None
    asyncio.run(go())


@pytest.mark.parametrize("start_over", [store.reset, store.wipe])
def test_starting_over_keeps_the_cases(start_over):
    async def go():
        db = Memory()
        await store.cases(db)
        await change(db, "DN-408", city="Reno, NV")
        await start_over(db)
        later(db)
        found = await store.cases(db)
        assert len(found) == 20 and found[1]["city"] == "Reno, NV"
    asyncio.run(go())


def test_new_people_still_start_at_21():
    async def go():
        db = Memory()
        item_id = await store.add_item(db, {"channel": "web", "text": "A woman in a red coat."})
        assert (await people.open_subject(db, item_id, {}, "x", None))["n"] == "Subject 21"
        assert len(await people.everyone(db, None)) == 21
    asyncio.run(go())
