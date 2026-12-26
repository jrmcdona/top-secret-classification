"""The API in contracts/API.md. No route here calls a model."""
import asyncio
import contextlib
import json
import logging
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse

from . import people, store, tracing, worker
from .auth import officer
from .db import Unavailable
from .models import Decision, NewArrest, NewItem, NewSubject, Wipe
from .settings import Settings

MAX_BODY = 300_000
Officer = Annotated[str, Depends(officer)]


class BodyLimit:
    """Refuses a body that is too large before it is all in memory."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        size, body = 0, []
        if scope["method"] in ("POST", "PUT", "PATCH", "DELETE"):
            while True:
                m = await receive()
                if m["type"] == "http.disconnect":
                    return
                size += len(m.get("body", b""))
                if size > MAX_BODY:
                    return await JSONResponse({"detail": "Too large"}, 413)(scope, receive, send)
                body.append(m.get("body", b""))
                if not m.get("more_body"):
                    break
            sent = False

            async def replay():
                nonlocal sent
                if sent:
                    return await receive()
                sent = True
                return {"type": "http.request", "body": b"".join(body), "more_body": False}
            return await self.app(scope, replay, send)
        return await self.app(scope, receive, send)


def create_app(settings: Settings | None = None, db=None) -> FastAPI:
    """db: one that is already open, to share it with the agents or a test."""
    s = settings or Settings.from_env()
    if not settings:  # started on its own, as in Azure
        tracing.start("api")
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("azure").setLevel(logging.WARNING)

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.db = db or s.database()
        if not db:
            await app.state.db.open()
        job = asyncio.create_task(worker.run(app.state.db)) if s.run_worker else None
        yield
        if job:
            job.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await job
        if not db:
            await app.state.db.close()

    app = FastAPI(title="Dragnet", description="Everything here is fiction.", lifespan=lifespan)
    app.state.passcode = s.passcode
    app.add_middleware(BodyLimit)
    if s.cors_origins:
        app.add_middleware(CORSMiddleware, allow_origins=list(s.cors_origins), allow_methods=["GET", "POST", "DELETE"],
                           allow_headers=["authorization", "content-type", "last-event-id"])

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, e: RequestValidationError):
        # Says what is wrong without repeating what was sent.
        return JSONResponse({"detail": [{"field": ".".join(str(x) for x in i["loc"][1:]), "problem": i["msg"]} for i in e.errors()]}, 422)

    @app.exception_handler(Unavailable)
    async def down(_: Request, e: Exception):
        logging.getLogger("dragnet").error("database: %s", e)
        return JSONResponse({"detail": "The database can't be reached. Try again"}, 503, {"Retry-After": "5"})

    @app.get("/healthz")
    async def alive():
        return {"ok": True}

    @app.get("/readyz")
    async def ready(request: Request):
        await request.app.state.db.ping()
        return {"ok": True}

    @app.post("/api/items", status_code=202)
    async def add_item(item: NewItem, request: Request):
        return {"id": await store.add_item(request.app.state.db, item.model_dump())}

    @app.get("/api/items/{item_id}")
    async def get_item(item_id: str, request: Request, _: Officer):
        found = await store.get_item(request.app.state.db, item_id) if item_id.isascii() and item_id.isprintable() else None
        if not found:
            raise HTTPException(404, "No such item")
        return found

    @app.get("/api/cases")
    async def cases(request: Request):
        return [{k: v for k, v in c.items() if k != "trail"} for c in await people.everyone(request.app.state.db, s.images_url)]

    @app.get("/api/cases/{code}")
    async def case(code: str, request: Request):
        for c in await people.everyone(request.app.state.db, s.images_url):
            if c["code"] == code:
                return c
        raise HTTPException(404, "No such case")

    @app.post("/api/subjects", status_code=201)
    async def add_subject(new: NewSubject, request: Request, who: Officer):
        result = await people.open_subject(request.app.state.db, new.itemId, new.look.model_dump(), who, s.images_url)
        if result == "missing":
            raise HTTPException(404, "No such item")
        if result == "exists":
            raise HTTPException(409, "This item already has a case")
        return result

    # No agent may call these. Agents have no passcode, and nothing in agents.py leads here.
    @app.post("/api/arrests", status_code=201)
    async def add_arrest(new: NewArrest, request: Request, who: Officer):
        result = await people.arrest(request.app.state.db, new.caseId, who)
        if result == "missing":
            raise HTTPException(404, "No such case")
        if result == "already":
            raise HTTPException(409, "Already in custody")
        return result

    @app.delete("/api/arrests", status_code=204)
    async def free_everyone(request: Request, who: Officer):
        await people.free_everyone(request.app.state.db, who)
        return Response(status_code=204)

    @app.get("/api/hops")
    async def hops(request: Request):
        return await store.history(request.app.state.db)

    # No agent may call these either.
    @app.post("/api/reset", status_code=204)
    async def reset(request: Request, who: Officer):
        await store.reset(request.app.state.db)
        await people.reset(request.app.state.db, who)
        logging.getLogger("dragnet").warning("everything was reset by the %s", who)
        return Response(status_code=204)

    @app.delete("/api/data")
    async def wipe(_: Wipe, request: Request, who: Officer):
        logging.getLogger("dragnet").warning("everything is being deleted by the %s", who)
        return {"deleted": await store.wipe(request.app.state.db)}

    @app.get("/api/events")
    async def events(request: Request, last_event_id: Annotated[str | None, Header()] = None):
        db = request.app.state.db
        # A browser that reconnects says where it was, and misses nothing. A new one starts from now.
        if last_event_id is None:
            start = await store.last_hop(db)
        elif last_event_id.isascii() and last_event_id.isdigit() and int(last_event_id) < 2**63:
            start = max(int(last_event_id), (await store._since(db))["seq"])  # what was reset is not sent again
        else:
            raise HTTPException(422, "Last-Event-ID must be a number from this stream")

        async def stream():
            seq, quiet = start, 0.0
            yield "retry: 2000\n\n"
            while not await request.is_disconnected():
                try:
                    hops = await store.hops_after(db, seq)
                except Unavailable:
                    return  # the browser reconnects from where it was
                for seq, hop in hops:
                    yield f"id: {seq}\nevent: hop\ndata: {json.dumps(hop, ensure_ascii=False)}\n\n"
                quiet = 0.0 if hops else quiet + 0.5
                if quiet >= 15:
                    yield ": still here\n\n"
                    quiet = 0.0
                await asyncio.sleep(0 if hops else 0.5)
        return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @app.get("/api/releases")
    async def releases(request: Request, _: Officer):
        return await store.waiting_releases(request.app.state.db)

    @app.post("/api/releases/{release_id}", status_code=204)
    async def decide(release_id: str, d: Decision, request: Request, who: Officer):
        ok = release_id.isascii() and release_id.isprintable()
        result = await store.decide_release(request.app.state.db, release_id, d.approve, who) if ok else "missing"
        if result == "missing":
            raise HTTPException(404, "No such release")
        if result == "decided":
            raise HTTPException(409, "Already decided")
        return Response(status_code=204)

    return app
