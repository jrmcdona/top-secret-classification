"""Evals for the API: 20 for each route, sent to a real server. The database is the one in memory, from backend/dragnet/db.py.

    python evals/api/run.py              all routes
    python evals/api/run.py get-events   one route
"""
import asyncio
import json
import logging
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import httpx
import uvicorn
from jsonschema import Draft202012Validator, FormatChecker

from dragnet import exchange, people, store, worker
from dragnet.agents import AGENTS
from dragnet.app import create_app
from dragnet.db import Memory
from dragnet.llm import Fake, ModelFailed
from dragnet.logs import Here, NoLogs
from dragnet.settings import Settings
from sound import tone

ROUTES = {"post-items": "POST /api/items", "get-item": "GET /api/items/{id}", "get-cases": "GET /api/cases", "get-case": "GET /api/cases/{id}",
          "get-events": "GET /api/events", "get-releases": "GET /api/releases", "post-release": "POST /api/releases/{id}",
          "post-subjects": "POST /api/subjects", "post-arrests": "POST /api/arrests", "delete-arrests": "DELETE /api/arrests",
          "get-hops": "GET /api/hops", "post-reset": "POST /api/reset", "delete-data": "DELETE /api/data",
          "post-recordings": "POST /api/recordings", "get-audio": "GET /api/items/{id}/audio", "get-logs": "GET /api/logs", "get-reviews": "GET /api/reviews", "post-review": "POST /api/reviews/{itemId}", "post-reply": "POST /api/items/{id}/replies"}
TOKEN = "for-tests-only"
PACKET = {"name": "NAME-7", "headline": "NAME-7 seen by SRC-9", "source": "SRC-9", "tearline": "NAME-7 may be in Tulsa", "level": "Sensitive", "origin": "fbi",
          "foreign": False, "danger": False, "usPerson": True, "originatorControl": False, "consent": False, "sourced": True, "needs": [], "needsName": []}
ENVELOPE = Draft202012Validator(json.loads((ROOT / "contracts/envelope.schema.json").read_text()), format_checker=FormatChecker())


class Server:
    def __init__(self, db, logs=None, **settings):
        self.s = uvicorn.Server(uvicorn.Config(create_app(Settings(**settings), db, logs), host="127.0.0.1", port=0, log_level="warning", timeout_graceful_shutdown=1))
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


class Logs(Here):
    """The page's logs, filled by the evals and by nothing else."""
    down = None

    async def open(self): ...
    async def close(self): ...

    async def latest(self):
        if self.down:
            raise NoLogs(self.down)
        return await super().latest()


LOGS = Logs()


class Case:
    def __init__(self, case: dict, db, http: httpx.AsyncClient):
        self.c, self.db, self.http, self.ids, self.last = case, db, http, {}, None

    def fill(self, s: str) -> str:
        for k in sorted(self.ids, key=len, reverse=True):
            s = s.replace(f"${k}", self.ids[k])
        return s

    def docs(self, kind: str, type: str, order: str) -> list[dict]:
        return sorted((d for d in self.db.docs[kind].values() if d["type"] == type), key=lambda d: d[order])

    async def step(self, s: dict) -> str | None:
        if "item" in s:
            self.last = await store.add_item(self.db, s["item"], s.get("source"))
            self.ids[f"item{sum(k.startswith('item') for k in self.ids) + 1}"] = self.last
        elif "log" in s:
            LOGS.add(**{"app": "api", **s["log"]})
        elif "lines" in s:
            for n in range(s["lines"]):
                LOGS.add("api", f"INFO: line {n}", at=f"2026-12-26T10:{n // 60:02}:{n % 60:02}Z")
        elif "logs_down" in s:
            LOGS.down = s["logs_down"]
        elif "agents" in s:  # runs them until nothing is due. A null answer: that model fails
            llm = Fake({k: ModelFailed("down") if v is None else v for k, v in s["agents"].items()})
            for _ in range(20):
                if not any([await worker.work_one(self.db, n, a, llm) for n, a in {"mark": worker.mark, "hear": worker.hear, **AGENTS}.items()]):
                    break
        elif "later" in s:  # the waiting time before another try is over
            for d in self.db.docs["items"].values():
                d["claimUntil"] = 0
        elif "review" in s:
            r = await self.http.post(self.fill(f"/api/reviews/{s['review']}"), json=s["body"])
            return None if r.status_code == s["status"] else f"review: wanted {s['status']}, got {r.status_code}"
        elif "reply" in s:
            r = await self.http.post(self.fill(f"/api/items/{s['reply']}/replies"), json={"text": s["text"]})
            return None if r.status_code == s["status"] else f"reply: wanted {s['status']}, got {r.status_code}"
        elif "budget" in s:
            worker.DAILY_ITEMS = s["budget"]
        elif "lessons" in s:
            got = [d["decided"] for d in self.db.docs["releases"].values() if d["type"] == "lesson"]
            return differs(s["lessons"], got, "lessons")
        elif "recording" in s:
            v = s["recording"]
            self.last = await store.add_recording(self.db, tone(v.get("kind", "webm")), f"audio/{v.get('kind', 'webm')}", 2.0, v.get("kind", "webm"), v.get("about", {}))
            self.ids[f"item{sum(k.startswith('item') for k in self.ids) + 1}"] = self.last
        elif "send" in s:  # the same request again
            r = await self.http.post("/api/recordings", headers=self.headers({}), **self.upload(s["send"]))
            return None if r.status_code == s["status"] else f"sending again: wanted {s['status']}, got {r.status_code}"
        elif "say" in s:  # what the speech model answers. null: it fails
            heard = ModelFailed("down") if s["say"] is None else {"text": s["say"], "segments": s.get("segments")}
            while await worker.work_one(self.db, "transcriber", AGENTS["transcriber"], Fake({"Heard": heard})):
                pass
        elif "kinds" in s:
            got = [f"{h['from']} {h['to']} {h['kind']}" for h in self.docs("hops", "hop", "seq")]
            return differs(s["kinds"], got, "kinds")
        elif "files" in s:
            return differs(s["files"], len(self.db.audio.files), "files")
        elif "work" in s:
            for name, step in (("hear", worker.hear), ("mark", worker.mark)):
                while await worker.work_one(self.db, name, step):
                    pass
        elif "share" in s:
            await exchange.share(self.db, self.last, None, {**PACKET, **s["share"]["packet"]}, s["share"]["to"])
            for r in self.docs("releases", "release", "createdAt"):
                if r["id"] not in self.ids.values():
                    self.ids[f"rel{sum(k.startswith('rel') for k in self.ids) + 1}"] = r["id"]
        elif "decide" in s:
            assert await store.decide_release(self.db, self.fill(s["decide"]["release"]), s["decide"]["approve"], "release officer") == "ok"
        elif "subject" in s:
            assert isinstance(await people.open_subject(self.db, self.last, s["subject"], "release officer", None), dict)
        elif "arrest" in s:
            assert isinstance(await people.arrest(self.db, s["arrest"], "release officer"), dict)
        elif "free" in s:
            await people.free_everyone(self.db, "release officer")
        elif "reset" in s:
            await store.reset(self.db)
            await people.reset(self.db, "release officer")
        elif "wipe" in s:
            await store.wipe(self.db)
        elif "answers" in s:  # a path, and the status it should have
            r = await self.http.get(self.fill(s["answers"]), headers={"authorization": f"Bearer {TOKEN}"})
            return None if r.status_code == s["status"] else f"{s['answers']}: wanted {s['status']}, got {r.status_code}"
        elif "history" in s:
            got = [h["kind"] for h in (await self.http.get("/api/hops")).json()["hops"]]
            return differs(s["history"], got, "history")
        elif "kept" in s:
            got = {t: sum(d.get("type", "item") == t for box in self.db.docs.values() for d in box.values()) for t in s["kept"]}
            return differs(s["kept"], got, "kept")
        elif "records" in s:
            got = [d["caseId"] if d["type"] == "arrest" else d["caseIds"] for d in self.db.docs["hops"].values() if d["type"] in ("arrest", "freed")]
            return differs(s["records"], got, "records")
        elif "get" in s:
            r = await self.http.get(self.fill(s["get"]), headers={"authorization": f"Bearer {TOKEN}"})
            if r.status_code != 200:
                return f"{s['get']} answered {r.status_code}"
            if "count" in s and len(r.json()) != s["count"]:
                return f"{s['get']}: wanted {s['count']}, got {len(r.json())}"
            if "custody" in s and (got := [c["code"] for c in r.json() if c["state"] == "in custody"]) != s["custody"]:
                return f"wanted {s['custody']} in custody, got {got}"
            return differs(s["expect"], r.json(), s["get"]) if "expect" in s else None
        elif "decisions" in s:
            got = [r["approved"] for r in self.docs("releases", "decision", "decided_at")]
            return differs(s["decisions"], got, "decisions")
        elif "sent" in s:
            got = [r["to"] for r in self.docs("hops", "hop", "seq") if r["kind"] in ("full", "tearline")]
            return differs(s["sent"], got, "sent")
        elif "record" in s:
            return differs(s["record"], self.docs("releases", "decision", "decided_at")[0], "record")
        else:
            raise ValueError(f"unknown step {s}")
        return None

    def headers(self, q: dict) -> dict:
        h = {"x-forwarded-for": self.c["id"], **q.get("headers", {})}  # each eval is a sender of its own
        if q.get("auth"):
            h["authorization"] = f"Bearer {TOKEN if q['auth'] == 'officer' else 'not-the-token'}"
        return h

    @staticmethod
    def upload(u: dict) -> dict:
        """What a page sends for a recording. `raw` replaces the sound, and `pad` makes the file larger."""
        data = u["raw"].encode() if "raw" in u else tone(u.get("kind", "webm"), u.get("seconds", 2)) + b"\0" * u.get("pad", 0)
        files = {} if u.get("no_file") else {u.get("as", "file"): ("recording", data[:u.get("cut")], u.get("type", "audio/webm;codecs=opus"))}
        return {"data": u.get("fields", {}), "files": files}

    async def run(self) -> str | None:
        self.db.docs["hops"].pop(f"budget-{store.now_iso()[:10]}", None)
        self.db.audio.files.clear()
        LOGS.raw.clear()
        worker.DAILY_ITEMS = 200
        LOGS.down = None
        for kind in self.db.docs.values():  # all but the counter: numbers are never used twice
            for id in [i for i in kind if i != "counter"]:
                del kind[id]
        begin = await store.last_hop(self.db)
        for s in self.c.get("given", []):
            await self.step(s)
        q, e = self.c["request"], self.c["expect"]
        if "kinds" in e:
            return await self.listen(q, e, begin)
        kw = self.upload(q["upload"]) if "upload" in q else {"content": json.dumps({"channel": "web", "text": "x" * q["big"]})} if "big" in q else {"json": json.loads(self.fill(json.dumps(q["body"])))} if "body" in q else {}
        r = await self.http.request(q["method"], self.fill(q["path"]), headers=self.headers(q), **kw)
        if r.status_code != e["status"]:
            return f"wanted {e['status']}, got {r.status_code} {r.text[:200]}"
        if d := self.judge(e, r):
            return d
        for s in self.c.get("then", []):
            if d := await self.step(s):
                return d
        return None

    def judge(self, e: dict, r: httpx.Response) -> str | None:
        for word in e.get("lacks", []):
            if word in r.text:
                return f"the answer contains {word!r}"
        for word in e.get("has", []):
            if word not in r.text:
                return f"the answer lacks {word!r}"
        if "sound" in e:
            if r.content != tone(e["sound"]) or r.headers["content-type"] != f"audio/{e['sound']}" or "no-store" not in r.headers["cache-control"]:
                return f"not the recording that was sent: {r.headers['content-type']}, {len(r.content)} bytes"
            return None
        if e["status"] == 204:
            return "a 204 has no body" if r.content else None
        b = r.json()
        if "new" in e:
            if set(b) != {"id"} or not b["id"].startswith(e["new"]):
                return f"wanted only an id, got {b}"
            self.ids["new"] = b["id"]
        if "logs" in e:
            if set(b) != {"asOf", "logs"} or any(set(x) != {"id", "at", "app", "source", "level", "text"} for x in b["logs"]):
                return "wrong fields"
            if len(e["logs"]) != len(b["logs"]):
                return f"wanted {len(e['logs'])} lines, got {len(b['logs'])}"
            for want, got in zip(e["logs"], b["logs"]):
                if d := differs(want, got, "line"):
                    return d
        if "lines" in e and len(b["logs"]) != e["lines"]:
            return f"wanted {e['lines']} lines, got {len(b['logs'])}"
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
        if "history" in e:
            if d := differs(e["history"], [h["kind"] for h in b["hops"]], "history"):
                return d
            if set(b) != {"last", "hops"} or any(set(h) != {"id", "at", "itemId", "caseId", "from", "to", "kind", "says"} for h in b["hops"]):
                return "wrong fields"
            if "has_case" in e and b["hops"][0]["caseId"] != e["has_case"]:
                return "wrong case"
        e = json.loads(self.fill(json.dumps(e)))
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
    db, misses = Memory(), 0
    with Server(db, LOGS, passcode=TOKEN, run_worker=False) as server:
        async with httpx.AsyncClient(base_url=server.url, timeout=10) as http:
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
