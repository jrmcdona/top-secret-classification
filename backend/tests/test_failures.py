"""What must hold when things go wrong. Needs TEST_DATABASE_URL, as the evals do."""
import asyncio
import time
from collections import Counter

import httpx
import jwt
import psycopg
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from run import PACKET, TOKEN, Server

from dragnet import exchange, store, worker
from dragnet.auth import Auth
from dragnet.settings import Settings


def with_db(url, work):
    async def go():
        async with store.pool(url) as db:
            return await work(db)
    return asyncio.run(go())


async def rows(db, sql):
    async with db.connection() as conn:
        return await (await conn.execute(sql)).fetchall()


async def drain(db):
    while await worker.work_one(db):
        pass


def test_worker_dies_in_the_middle(url, monkeypatch):
    async def work(db):
        await store.add_item(db, {"channel": "web", "text": "Seen by the river today."})
        real = worker.add_hops

        async def die(conn, *a):
            await real(conn, *a)
            raise asyncio.CancelledError  # after every write, just before the commit
        monkeypatch.setattr(worker, "add_hops", die)
        with pytest.raises(asyncio.CancelledError):
            await worker.work_one(db)
        assert (await rows(db, "select status from dragnet.items"))[0]["status"] == "received"
        monkeypatch.setattr(worker, "add_hops", real)
        await drain(db)
        return [r["kind"] for r in await rows(db, "select kind from dragnet.hops order by seq")]
    assert with_db(url, work) == ["arrive", "store", "mark", "read"]


def test_one_bad_item_does_not_block_the_rest(url, monkeypatch):
    real = worker.classify

    def classify(text, *a):
        if "poison" in text:
            raise ValueError("no")
        return real(text, *a)
    monkeypatch.setattr(worker, "classify", classify)

    async def work(db):
        for t in ("poison in the tea room", "Seen by the river today."):
            await store.add_item(db, {"channel": "web", "text": t})
        await drain(db)
        assert [r["status"] for r in await rows(db, "select status from dragnet.items order by arrival")] == ["failed", "routed"]
        assert len(await rows(db, "select 1 from dragnet.hops where kind = 'alert' and receiver = 'officer'")) == 1
    with_db(url, work)


def test_burst_of_3000_over_http(url):
    """None is lost, none is handled twice though two workers share the queue, and urgent ones go first."""
    async def work(db):
        with Server(url, dev_token=TOKEN, run_worker=False) as s:
            async with httpx.AsyncClient(base_url=s.url, timeout=60, limits=httpx.Limits(max_connections=40)) as http:
                gate, slow = asyncio.Semaphore(40), []

                async def send(i):
                    text = f"He has a gun at pump {i}." if i % 100 == 99 else f"A quiet man at table {i}."
                    async with gate:
                        t = time.perf_counter()
                        r = await http.post("/api/items", json={"channel": "web", "text": text})
                        slow.append(time.perf_counter() - t)
                    assert r.status_code == 202
                    return r.json()["id"]
                ids = await asyncio.gather(*(send(i) for i in range(3000)))
        slow.sort()
        print(f"\nanswered in {slow[1500] * 1000:.0f} ms (middle), {slow[2970] * 1000:.0f} ms (99 of 100), {slow[-1] * 1000:.0f} ms (slowest)")
        assert slow[2970] < 1
        await asyncio.gather(drain(db), drain(db))
        done = await rows(db, "select id, urgent from dragnet.items where status = 'routed'")
        assert {r["id"] for r in done} == set(ids) and len(ids) == 3000
        marks = [r["item_id"] for r in await rows(db, "select item_id from dragnet.hops where kind = 'mark' order by seq")]
        assert max(Counter(marks).values()) == 1
        urgent = {r["id"] for r in done if r["urgent"]}
        assert len(urgent) == 30 and urgent <= set(marks[:32])
    with_db(url, work)


def test_the_same_lead_400_times(url):
    async def work(db):
        await asyncio.gather(*(store.add_item(db, {"channel": "web", "text": "White truck at the motel."}) for _ in range(400)))
        await drain(db)
        r = await rows(db, "select route->>'endpoint' as e, count(*) as n, count(distinct content_hash) as sources from dragnet.items group by 1 order by 1")
        assert [(x["e"], x["n"]) for x in r] == [("fast", 1), ("rules", 399)] and {x["sources"] for x in r} == {1}
    with_db(url, work)


def test_ten_officers_at_once(url):
    async def work(db):
        item = await store.add_item(db, {"channel": "web", "text": "Seen by the river today."})
        await exchange.share(db, item, None, {**PACKET, "level": "Secret", "needs": ["marshals"]}, "marshals")
        rel = (await store.waiting_releases(db))[0]["id"]
        out = Counter(await asyncio.gather(*(store.decide_release(db, rel, n % 2 == 0, f"officer {n}") for n in range(10))))
        assert out == {"ok": 1, "decided": 9} and len(await rows(db, "select 1 from dragnet.decisions")) == 1
        assert len(await rows(db, "select 1 from dragnet.hops where sender = 'exchange' and receiver = 'marshals'")) == 1
    with_db(url, work)


def test_sharing_twice_sends_once(url):
    async def work(db):
        item = await store.add_item(db, {"channel": "web", "text": "Seen by the river today."})
        for _ in range(2):
            await exchange.share(db, item, None, {**PACKET, "needs": ["local"]}, "local")
        assert len(await rows(db, "select 1 from dragnet.hops where receiver = 'local'")) == 1
    with_db(url, work)


def test_decisions_cannot_be_changed(url):
    test_ten_officers_at_once(url)
    with psycopg.connect(url) as c:
        for sql in ("update dragnet.decisions set approved = not approved", "delete from dragnet.decisions"):
            with pytest.raises(psycopg.errors.RaiseException), c.transaction():
                c.execute(sql)


def test_worker_runs_inside_the_server(url):
    with Server(url, dev_token=TOKEN) as s, httpx.Client(base_url=s.url, headers={"authorization": f"Bearer {TOKEN}"}) as http:
        i = http.post("/api/items", json={"channel": "web", "text": "He has a gun."}).json()["id"]
        until = time.time() + 10  # the target for a danger alert
        while (item := http.get(f"/api/items/{i}").json())["status"] != "routed" and time.time() < until:
            time.sleep(0.05)
        assert item["route"]["alert"]


def test_database_is_down():
    with Server("postgresql://x:x@127.0.0.1:1/none", dev_token=TOKEN, run_worker=False) as s, httpx.Client(base_url=s.url, timeout=30) as http:
        assert http.get("/healthz").status_code == 200
        assert http.get("/api/cases").status_code == 200
        assert http.get("/readyz").status_code == 503
        r = http.post("/api/items", json={"channel": "web", "text": "Seen by the river today."})
        assert r.status_code == 503 and "127.0.0.1" not in r.text


# ---- Sign-in with Supabase tokens, signed here with a key made for the test ----
SITE = "https://example.supabase.co"
KEY = ec.generate_private_key(ec.SECP256R1())


class Keys:
    def get_signing_key_from_jwt(self, token):
        jwt.get_unverified_header(token)
        return type("K", (), {"key": KEY.public_key()})


def status(monkey_claims: dict, key=KEY, alg="ES256"):
    a = Auth(Settings(database_url="", supabase_url=SITE))
    a.__dict__["keys"] = Keys()
    claims = {"sub": "u1", "email": "vera@example.com", "aud": "authenticated", "iss": f"{SITE}/auth/v1", "exp": time.time() + 60,
              "app_metadata": {"role": "release_officer"}, **monkey_claims}
    try:
        return asyncio.run(a.officer(jwt.encode({k: v for k, v in claims.items() if v is not None}, key, algorithm=alg)))
    except Exception as e:
        return getattr(e, "status_code", repr(e))


def test_sign_in():
    assert status({}) == "vera@example.com"
    assert status({"app_metadata": {}}) == 403
    assert status({"app_metadata": {}, "user_metadata": {"role": "release_officer"}}) == 403  # users can edit this one themselves
    assert status({"exp": time.time() - 60}) == 401
    assert status({"exp": None}) == 401
    assert status({"aud": "anon"}) == 401
    assert status({"iss": "https://other.supabase.co/auth/v1"}) == 401
    assert status({}, key=ec.generate_private_key(ec.SECP256R1())) == 401
    assert status({}, key="s" * 40, alg="HS256") == 401


def test_nobody_is_an_officer_when_sign_in_is_not_set_up():
    with pytest.raises(Exception) as e:
        asyncio.run(Auth(Settings(database_url="")).officer("anything"))
    assert e.value.status_code == 401


def test_local_token_is_refused_beside_supabase(monkeypatch):
    for k, v in {"DATABASE_URL": "x", "SUPABASE_URL": SITE, "DEV_OFFICER_TOKEN": "t"}.items():
        monkeypatch.setenv(k, v)
    with pytest.raises(RuntimeError):
        Settings.from_env()
