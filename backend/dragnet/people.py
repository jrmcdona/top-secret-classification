"""The cases, the people added since, and who is in custody.

All of it is in one partition, with one roster. Every change replaces the roster and adds its record in the same write, so a number
is never given twice, and two officers can't both make the same arrest. Records are only ever added.
"""
import contextlib

from . import review
from .db import Conflict, Unavailable
from .store import PEOPLE as HERE, SEED, _pause, active, add_hops, cases, known_case, now_iso

TWENTY = len(SEED)  # new people are numbered from here
_BLANK = {k: None for k in SEED[0]} | {"aka": [], "trail": []}


def code_of(number: int) -> str:
    return f"DN-{394 + 7 * number}"  # as the twenty are numbered: 401, 408, 415


async def _roster(db) -> tuple[dict, bool]:
    r = await db.get("hops", "roster", HERE)
    return r or {"id": "roster", "stream": HERE, "type": "roster", "last": TWENTY, "records": 0, "custody": [], "ttl": -1}, bool(r)


async def _save(db, roster: dict, there: bool, record: dict) -> None:
    record = {**record, "stream": HERE, "ttl": -1}
    await db.write("hops", HERE, create=[record] if there else [roster, record], replace=[roster] if there else [])


def _show(c: dict, custody: list[str], images: dict, look: dict | None) -> dict:
    return {**c, "look": look, "state": "in custody" if c["code"] in custody else "at large", "images": images}


def _subject(d: dict, custody: list[str], images_url: str | None) -> dict:
    """Nothing the signal said is in here, because anyone may read this."""
    c = {**_BLANK, "n": f"Subject {d['number']}", "id": d["number"], "code": d["code"], "seen": d["seen"]}
    at = {k: f"{images_url}/{d['images'][k]}" if images_url and d["images"][k] else None for k in ("face", "arrest")}
    return _show(c, custody, {"status": d["images"]["status"], **at}, d["look"])


async def everyone(db, images_url: str | None) -> list[dict]:
    roster, _ = await _roster(db)
    first = [_show(c, roster["custody"], {"status": "ready", "face": f"assets/{c['id']}.jpg", "arrest": f"assets/walk-{c['id']}.jpg"}, None) for c in await cases(db)]
    return first + [_subject(d, roster["custody"], images_url) for d in await db.find("subjects", 1000, partition=HERE) if d["number"] > roster.get("hidden", 0)]


async def open_subject(db, item_id: str, look: dict, by: str, images_url: str | None) -> dict | str:
    """The new case, or missing | exists."""
    item = await db.get("items", item_id, item_id)
    if not item or not await active(db, item_id):
        return "missing"
    for attempt in range(40):
        if await db.get("hops", f"subject_{item_id}", HERE):
            return "exists"
        roster, there = await _roster(db)
        number = roster["last"] = roster["last"] + 1
        d = {"id": f"subject_{item_id}", "type": "subject", "number": number, "code": code_of(number), "itemId": item_id, "look": look,
             "seen": item["receivedAt"][:10], "openedAt": now_iso(), "openedBy": by, "images": {"status": "drawing", "face": None, "arrest": None}}
        try:
            await _save(db, roster, there, d)
            return _subject(d, roster["custody"], images_url)
        except Conflict:
            await _pause(attempt)
    raise Conflict("people")


async def arrest(db, code: str, by: str) -> dict | str:
    """The record, or missing | already."""
    for attempt in range(40):
        roster, there = await _roster(db)
        if not await known_case(db, code) and code not in {code_of(n) for n in range(max(TWENTY, roster.get("hidden", 0)) + 1, roster["last"] + 1)}:
            return "missing"
        if code in roster["custody"]:
            return "already"
        roster["custody"].append(code)
        roster["records"] += 1
        r = {"id": f"arrest_{roster['records']}", "type": "arrest", "caseId": code, "at": now_iso(), "by": by}
        try:
            await _save(db, roster, there, r)
        except Conflict:
            await _pause(attempt)
            continue
        with contextlib.suppress(Conflict, Unavailable):  # the arrest is made, whatever happens to the queue
            await review.settle(db, code)
        return {k: r[k] for k in ("id", "caseId", "at", "by")}
    raise Conflict("people")


async def reset(db, by: str) -> None:
    """Hides everyone added so far, and sets everyone loose. Their numbers are not used again, and their records stay."""
    for attempt in range(40):
        roster, there = await _roster(db)
        if not roster["custody"] and roster["last"] <= max(TWENTY, roster.get("hidden", 0)):
            return
        freed, roster["custody"], roster["hidden"] = roster["custody"], [], roster["last"]
        roster["records"] += 1
        try:
            return await _save(db, roster, there, {"id": f"reset_{roster['records']}", "type": "reset", "caseIds": freed, "hidden": roster["last"], "at": now_iso(), "by": by})
        except Conflict:
            await _pause(attempt)
    raise Conflict("people")


async def free_everyone(db, by: str) -> None:
    for attempt in range(40):
        roster, there = await _roster(db)
        if not roster["custody"]:
            return
        freed, roster["custody"] = roster["custody"], []
        roster["records"] += 1
        try:
            return await _save(db, roster, there, {"id": f"release_{roster['records']}", "type": "freed", "caseIds": freed, "at": now_iso(), "by": by})
        except Conflict:
            await _pause(attempt)
    raise Conflict("people")


async def close_in(db, item_id: str) -> bool:
    """Makes the arrest by itself once everything is in place. The project's owner asked for this. A rule in code decides it, and no model:

    1. The case agent says act, and the skeptic agrees. Or a person said go ahead.
    2. Local police have been told. The FBI runs the case, so it knows already.
    Safe to call again. It does nothing for someone who is in custody.
    """
    d = await db.get("items", item_id, item_id)
    if not d or not d["caseId"] or not await active(db, item_id):
        return False
    s = d["steps"]
    sure = (s.get("skeptic") or {}).get("agrees") or (d.get("review") or {}).get("decision") == "go_on"
    if (s.get("case") or {}).get("recommendation") != "act" or not sure:
        return False
    # "after" means that it went out at once, because a life was at risk
    told = any(r["to"] == "local" and (r["status"] in ("sent", "approved") or r["human"] == "after") for r in await db.find("told", 50, partition=item_id))
    if not told or d["caseId"] in (await _roster(db))[0]["custody"] or not await known_case(db, d["caseId"]):
        return False
    await add_hops(db, item_id, d["caseId"], "arrest", [("local", "fbi", "act", "Arrest made. Local police and the FBI moved in")])  # first, so that a restart can't leave an arrest unseen
    return isinstance(await arrest(db, d["caseId"], f"the rules, after {item_id}"), dict)
