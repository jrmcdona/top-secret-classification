"""Everything that touches the database. Each function that changes something is one transaction."""
import hashlib
import json
import secrets
from datetime import datetime, timezone
from pathlib import Path

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

from .rules.router import full_text, is_danger

CASES = json.loads((Path(__file__).parent / "cases.json").read_text(encoding="utf-8"))
CASE_BY_CODE = {c["code"]: c for c in CASES}
NAMES = [c["n"] for c in CASES]
SOURCE = {"email": "inbox", "document": "docs", "phone": "calls", "web": "tips", "text": "tips", "social": "tips"}
ARRIVED = {"inbox": "New email", "docs": "New document", "calls": "New recording", "tips": "New lead", "stations": "A cable from overseas"}
_HOP_LOCK = 0x44524147


def new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(12)}"


def content_hash(subject: str | None, text: str | None) -> str:
    """The same words are the same tip, however they are spaced or capitalized."""
    words = " ".join(full_text(subject, text).casefold().split())
    return "sha256:" + hashlib.sha256(words.encode()).hexdigest()


def pool(url: str) -> AsyncConnectionPool:
    # No prepared statements: Supabase's transaction pooler doesn't keep them between transactions.
    return AsyncConnectionPool(url, min_size=1, max_size=10, open=False, timeout=10,
                               kwargs={"row_factory": dict_row, "prepare_threshold": None})


def _iso(t: datetime) -> str:
    return t.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


async def add_hops(conn, item_id: str, case_id: str | None, hops: list[tuple[str, str, str, str]]) -> None:
    """hops: (from, to, kind, says). The lock makes hops appear in the order of their numbers, so a reader never skips one."""
    await conn.execute("select pg_advisory_xact_lock(%s)", (_HOP_LOCK,))
    for sender, receiver, kind, says in hops:
        await conn.execute(
            "insert into dragnet.hops (id, item_id, case_id, sender, receiver, kind, says) values (%s,%s,%s,%s,%s,%s,%s)",
            (new_id("hop"), item_id, case_id, sender, receiver, kind, says))


def known_case(hint: str | None) -> str | None:
    return hint if hint in CASE_BY_CODE else None


async def add_item(db: AsyncConnectionPool, item: dict, source: str | None = None) -> str:
    item_id, source = new_id("itm"), source or SOURCE[item["channel"]]
    subject, text = item.get("subject"), item.get("text")
    async with db.connection() as conn:
        await conn.execute(
            """insert into dragnet.items (id, channel, source, office, mime, subject, body, language, form, messages,
                 content_hash, case_hint, contact, urgent) values (%s,%s,%s,%s,'text/plain',%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (item_id, item["channel"], source, item.get("office"), subject, text, item.get("language"), item.get("form"),
             item.get("messages"), content_hash(subject, text), item.get("caseHint"), item.get("contact"),
             is_danger(full_text(subject, text))))
        await add_hops(conn, item_id, known_case(item.get("caseHint")), [(source, "classify", "arrive", ARRIVED[source])])
    return item_id


async def get_item(db: AsyncConnectionPool, item_id: str) -> dict | None:
    async with db.connection() as conn:
        r = await (await conn.execute("select * from dragnet.items where id = %s", (item_id,))).fetchone()
    if not r:
        return None
    return {"id": r["id"], "channel": r["channel"], "from": r["source"], "office": r["office"], "receivedAt": _iso(r["received_at"]),
            "mime": r["mime"], "subject": r["subject"], "text": r["body"], "language": r["language"], "form": r["form"],
            "messages": r["messages"], "contentHash": r["content_hash"], "caseHint": r["case_hint"], "contact": r["contact"],
            "mark": r["mark"], "route": r["route"], "status": r["status"]}


async def last_hop(db: AsyncConnectionPool) -> int:
    async with db.connection() as conn:
        return (await (await conn.execute("select coalesce(max(seq), 0) as n from dragnet.hops")).fetchone())["n"]


async def hops_after(db: AsyncConnectionPool, seq: int, limit: int = 200) -> list[tuple[int, dict]]:
    async with db.connection() as conn:
        rows = await (await conn.execute("select * from dragnet.hops where seq > %s order by seq limit %s", (seq, limit))).fetchall()
    return [(r["seq"], {"id": r["id"], "at": _iso(r["at"]), "itemId": r["item_id"], "caseId": r["case_id"],
                        "from": r["sender"], "to": r["receiver"], "kind": r["kind"], "says": r["says"]}) for r in rows]


async def waiting_releases(db: AsyncConnectionPool) -> list[dict]:
    """Life at risk first: those have already been sent, and need a look soonest."""
    async with db.connection() as conn:
        rows = await (await conn.execute(
            "select * from dragnet.releases where status = 'waiting' order by human = 'after' desc, created_at, id")).fetchall()
    return [_release(r) for r in rows]


def _release(r: dict) -> dict:
    return {"id": r["id"], "itemId": r["item_id"], "caseId": r["case_id"], "to": r["receiver"], "verdict": r["verdict"],
            "rule": r["rule"], "human": r["human"], "level": r["level"], "text": r["body"], "masked": r["masked"],
            "createdAt": _iso(r["created_at"])}


async def decide_release(db: AsyncConnectionPool, release_id: str, approve: bool, by: str) -> str:
    """ok | missing | decided. Two officers at once: the first one wins, and nothing is sent twice."""
    from .rules.policy import AGENCIES
    async with db.connection() as conn:
        r = await (await conn.execute(
            "update dragnet.releases set status = %s where id = %s and status = 'waiting' returning *",
            ("approved" if approve else "refused", release_id))).fetchone()
        if not r:
            found = await (await conn.execute("select 1 from dragnet.releases where id = %s", (release_id,))).fetchone()
            return "decided" if found else "missing"
        await conn.execute("insert into dragnet.decisions (release_id, approved, decided_by, saw) values (%s,%s,%s,%s)",
                           (release_id, approve, by, Jsonb(_release(r))))
        name, to = AGENCIES[r["receiver"]]["name"], r["receiver"]
        if r["human"] == "after":
            hop = ("officer", "exchange", "ok" if approve else "deny", f"{name}: already sent. Reviewed, and {'agreed' if approve else 'not agreed'}")
        elif approve:
            hop = ("exchange", to, r["verdict"], sent_says(name, r["verdict"], r["masked"]))
        else:
            hop = ("exchange", to, "deny", f"{name}: refused by the release officer")
        await add_hops(conn, r["item_id"], r["case_id"], [hop])
        await conn.execute(
            """update dragnet.items set status = 'done' where id = %s and status = 'waiting'
                 and not exists (select 1 from dragnet.releases where item_id = %s and status = 'waiting')""",
            (r["item_id"], r["item_id"]))
    return "ok"


def sent_says(name: str, verdict: str, masked: bool) -> str:
    return f"{name}: {'full report' if verdict == 'full' else 'tear line only'}{', name hidden' if masked else ''}"
