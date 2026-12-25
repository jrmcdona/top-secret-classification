"""Evals for the API: 20 for each route, sent to a real server with a real Postgres behind it.

    python evals/api/run.py              all routes
    python evals/api/run.py get-events   one route

Needs TEST_DATABASE_URL. It must be a local database with "test" in its name, because every case empties the tables.
"""
import asyncio
import json
import logging
import os
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import httpx
import psycopg
import uvicorn
from jsonschema import Draft202012Validator, FormatChecker
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row

from dragnet import exchange, store, worker
from dragnet.app import create_app
from dragnet.settings import Settings

ROUTES = {"post-items": "POST /api/items", "get-item": "GET /api/items/{id}", "get-cases": "GET /api/cases", "get-case": "GET /api/cases/{id}",
          "get-events": "GET /api/events", "get-releases": "GET /api/releases", "post-release": "POST /api/releases/{id}"}
TOKEN = "for-tests-only"
PACKET = {"name": "NAME-7", "headline": "NAME-7 seen by SRC-9", "source": "SRC-9", "tearline": "NAME-7 may be in Tulsa", "level": "Sensitive", "origin": "fbi",
          "foreign": False, "danger": False, "usPerson": True, "originatorControl": False, "consent": False, "sourced": True, "needs": [], "needsName": []}
ENVELOPE = Draft202012Validator(json.loads((ROOT / "contracts/envelope.schema.json").read_text()), format_checker=FormatChecker())


def test_database() -> str:
    url = os.environ.get("TEST_DATABASE_URL", "")
    d = conninfo_to_dict(url) if url else {}
    if d.get("host") not in ("localhost", "127.0.0.1") or "test" not in (d.get("dbname") or ""):
        raise SystemExit('Set TEST_DATABASE_URL to a local database with "test" in its name. Its tables are emptied.')
    return url


def reset(url: str) -> None:
    with psycopg.connect(url, autocommit=True) as c:
        c.execute("drop schema if exists dragnet cascade")
        for f in sorted((ROOT / "supabase/migrations").glob("*.sql")):
            c.execute(f.read_text())


class Server:
    def __init__(self, url: str, **settings):
        self.s = uvicorn.Server(uvicorn.Config(create_app(Settings(database_url=url, **settings)), host="127.0.0.1", port=0, log_level="warning", timeout_graceful_shutdown=1))
        self.t = threading.Thread(target=self.s.run, daemon=True)

    def __enter__(self):
        self.t.start()
        while not self.s.started:
            if not self.t.is_alive():
                raise RuntimeError("the server did not start")
            time.sleep(0.02)
        self.url = f"http://127.0.0.1:{self.s.servers[0].sockets[0].getsockname()[1]}"
        return self

    def __exit__(self, *_):
        self.s.should_exit = True
        self.t.join(10)


def differs(want, got, at="answer") -> str | None:
    """Objects may hold more than was asked for. Everything else must be equal."""
    if isinstance(want, dict):
        if not isinstance(got, dict):
            return f"{at}: wanted an object, got {got!r}"
        for k, v in want.items():
            if k not in got:
                return f"{at}.{k}: missing"
            if d := differs(v, got[k], f"{at}.{k}"):
                return d
        return None
    return None if type(want) is type(got) and want == got else f"{at}: wanted {want!r}, got {got!r}"


class Case:
    def __init__(self, case: dict, db, http: httpx.AsyncClient):
        self.c, self.db, self.http, self.ids, self.last = case, db, http, {}, None

    def fill(self, s: str) -> str:
        for k in sorted(self.ids, key=len, reverse=True):
            s = s.replace(f"${k}", self.ids[k])
        return s

    async def rows(self, sql: str, *a) -> list[dict]:
        async with self.db.connection() as conn:
            return await (await conn.execute(sql, a)).fetchall()

    async def step(self, s: dict) -> str | None:
        if "item" in s:
            self.last = await store.add_item(self.db, s["item"], s.get("source"))
            self.ids[f"item{sum(k.startswith('item') for k in self.ids) + 1}"] = self.last
        elif "work" in s:
            while await worker.work_one(self.db):
                pass
        elif "share" in s:
            await exchange.share(self.db, self.last, None, {**PACKET, **s["share"]["packet"]}, s["share"]["to"])
            for r in await self.rows("select id from dragnet.releases order by created_at"):
                if r["id"] not in self.ids.values():
                    self.ids[f"rel{sum(k.startswith('rel') for k in self.ids) + 1}"] = r["id"]
        elif "decide" in s:
            assert await store.decide_release(self.db, self.fill(s["decide"]["release"]), s["decide"]["approve"], "local officer") == "ok"
        elif "get" in s:
            r = await self.http.get(self.fill(s["get"]), headers={"authorization": f"Bearer {TOKEN}"})
            if r.status_code != 200:
                return f"{s['get']} answered {r.status_code}"
            if "count" in s and len(r.json()) != s["count"]:
                return f"{s['get']}: wanted {s['count']}, got {len(r.json())}"
            return differs(s["expect"], r.json(), s["get"]) if "expect" in s else None
        elif "decisions" in s:
            got = [r["approved"] for r in await self.rows("select approved from dragnet.decisions order by decided_at")]
            return differs(s["decisions"], got, "decisions")
        elif "sent" in s:
            got = [r["receiver"] for r in await self.rows("select receiver from dragnet.hops where kind in ('full','tearline') order by seq")]
            return differs(s["sent"], got, "sent")
        elif "record" in s:
            return differs(s["record"], (await self.rows("select * from dragnet.decisions"))[0], "record")
        else:
            raise ValueError(f"unknown step {s}")
        return None

    def headers(self, q: dict) -> dict:
        h = dict(q.get("headers", {}))
        if q.get("auth"):
            h["authorization"] = f"Bearer {TOKEN if q['auth'] == 'officer' else 'not-the-token'}"
        return h

    async def run(self) -> str | None:
        async with self.db.connection() as conn:
            await conn.execute("truncate dragnet.items, dragnet.hops, dragnet.releases, dragnet.decisions")
        begin = await self.top()
        for s in self.c.get("given", []):
            await self.step(s)
        q, e = self.c["request"], self.c["expect"]
        if "kinds" in e:
            return await self.listen(q, e, begin)
        kw = {"content": json.dumps({"channel": "web", "text": "x" * q["big"]})} if "big" in q else {"json": q["body"]} if "body" in q else {}
        r = await self.http.request(q["method"], self.fill(q["path"]), headers=self.headers(q), **kw)
        if r.status_code != e["status"]:
            return f"wanted {e['status']}, got {r.status_code} {r.text[:200]}"
        if d := self.judge(e, r):
            return d
        for s in self.c.get("then", []):
            if d := await self.step(s):
                return d
        return None

    async def top(self) -> int:
        """The last number used, even when the tables have been emptied."""
        r = (await self.rows("select last_value, is_called from dragnet.hops_seq_seq"))[0]
        return r["last_value"] if r["is_called"] else 0

    def judge(self, e: dict, r: httpx.Response) -> str | None:
        for word in e.get("lacks", []):
            if word in r.text:
                return f"the answer contains {word!r}"
        if e["status"] == 204:
            return "a 204 has no body" if r.content else None
        b = r.json()
        if "new" in e:
            if set(b) != {"id"} or not b["id"].startswith(e["new"]):
                return f"wanted only an id, got {b}"
            self.ids["new"] = b["id"]
        if "count" in e and len(b) != e["count"]:
            return f"wanted {e['count']}, got {len(b)}"
        if "unique" in e and len({x[e["unique"]] for x in b}) != len(b):
            return f"{e['unique']} repeats"
        if "find" in e and not any(differs(e["find"], x) is None for x in b):
            return f"nothing matches {e['find']}"
        if "trail" in e and len(b["trail"]) != e["trail"]:
            return "wrong trail"
        if e.get("schema") and (bad := [x.message for x in ENVELOPE.iter_errors(b)]):
            return f"breaks the envelope: {bad}"
        for k, got in (("body", b), ("first", b[0] if isinstance(b, list) and b else None), ("last", b[-1] if isinstance(b, list) and b else None)):
            if k in e and (d := differs(e[k], got, k)):
                return d
        return None

    async def listen(self, q: dict, e: dict, begin: int) -> str | None:
        h = self.headers(q)
        if "from" in q:
            h["last-event-id"] = str(begin + q["from"])
        hops, raw = [], ""
        async with self.http.stream("GET", q["path"], headers=h) as r:
            if r.status_code != 200 or not r.headers["content-type"].startswith("text/event-stream"):
                return f"got {r.status_code} {r.headers.get('content-type')}"
            lines = r.aiter_lines()
            await anext(lines)
            for s in self.c.get("during", []):
                await self.step(s)

            async def read():
                nonlocal raw
                async for line in lines:
                    raw += line + "\n"
                    if line.startswith("data: "):
                        hops.append(json.loads(line[6:]))
            try:  # long enough for the next look at the table, so that extra messages are caught too
                await asyncio.wait_for(read(), 1.3)
            except TimeoutError:
                pass
        if d := differs(e["kinds"], [x["kind"] for x in hops], "kinds"):
            return d
        for x in hops:
            if set(x) != {"id", "at", "itemId", "caseId", "from", "to", "kind", "says"}:
                return f"wrong fields: {sorted(x)}"
            if d := differs(e.get("each", {}), x, "hop"):
                return d
        for word in e.get("lacks", []):
            if word in raw:
                return f"the stream contains {word!r}"
        return next((f"the stream lacks {w!r}" for w in e.get("has", []) if w not in raw), None)


def load(name: str) -> list[dict]:
    return [json.loads(x) for x in (HERE / f"{name}.jsonl").read_text(encoding="utf-8").splitlines()]


async def main(names: list[str]) -> int:
    logging.getLogger("httpx").setLevel(logging.WARNING)
    url = test_database()
    reset(url)
    misses = 0
    with Server(url, dev_token=TOKEN, run_worker=False) as server:
        async with store.pool(url) as db, httpx.AsyncClient(base_url=server.url, timeout=10) as http:
            for name in names:
                cases, bad = load(name), []
                for case in cases:
                    try:
                        why = await Case(case, db, http).run()
                    except Exception as x:
                        why = f"{type(x).__name__}: {x}"
                    if why:
                        bad.append(f"  MISS {case['id']}  {case['what']}\n       {why}")
                misses += len(bad)
                print(f"{ROUTES[name]:<26} {len(cases) - len(bad)} of {len(cases)}", *bad, sep="\n")
    print("PASS" if not misses else f"{misses} missed")
    return 1 if misses else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1:] or list(ROUTES))))
