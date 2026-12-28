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
from pydantic import ValidationError
from starlette.datastructures import UploadFile

from . import audio, people, review, store, texting, tracing, worker
from .auth import NAME, officer
from .db import Unavailable
from .limits import SenderLimit
from .logs import NoLogs
from .models import Decision, NewArrest, NewItem, NewRecording, NewReply, NewSubject, ReviewDecision, Wipe
from .settings import Settings

MAX_BODY = 300_000
MAX_UPLOADS = 8  # at once. Each may be 5 MB, and they are held in memory
Officer = Annotated[str, Depends(officer)]


class BodyLimit:
    """Refuses a body that is too large before it is all in memory."""

    def __init__(self, app):
        self.app, self.uploads = app, 0

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] != "/api/recordings":
            return await self.limit(scope, receive, send, MAX_BODY)
        if self.uploads >= MAX_UPLOADS:
            return await JSONResponse({"detail": "Too many recordings at once. Try again"}, 503, {"Retry-After": "5"})(scope, receive, send)
        self.uploads += 1
        try:
            await self.limit(scope, receive, send, audio.MAX_BYTES + 20_000)
        finally:
            self.uploads -= 1

    async def limit(self, scope, receive, send, most: int):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        size, body = 0, []
        if scope["method"] in ("POST", "PUT", "PATCH", "DELETE"):
            while True:
                m = await receive()
                if m["type"] == "http.disconnect":
                    return
                size += len(m.get("body", b""))
                if size > most:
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


def create_app(settings: Settings | None = None, db=None, logs=None) -> FastAPI:
    """db: one that is already open, to share it with the agents or a test. logs: where to read them, for a test."""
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
        app.state.logs = logs or s.logs()
        if app.state.logs:
            await app.state.logs.open()
        jobs = [asyncio.create_task(worker.run(app.state.db, n, step)) for n, step in (("mark", worker.mark), ("hear", worker.hear))] if s.run_worker else []
        yield
        for job in jobs:
            job.cancel()
        await asyncio.gather(*jobs, return_exceptions=True)
        if app.state.logs:
            await app.state.logs.close()
        if not db:
            await app.state.db.close()

    app = FastAPI(title="Dragnet", description="Everything here is fiction.", lifespan=lifespan)
    app.state.passcode = s.passcode
    senders = audio.Senders()
    app.add_middleware(BodyLimit)
    app.add_middleware(SenderLimit, tips=s.tips, changes=s.changes)  # inside CORS, or a page could not read the answer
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
    async def get_item(item_id: str, request: Request):
        found = await store.get_item(request.app.state.db, item_id) if item_id.isascii() and item_id.isprintable() else None
        if not found:
            raise HTTPException(404, "No such item")
        return found

    @app.post("/api/items/{item_id}/replies", status_code=204)
    async def add_reply(item_id: str, new: NewReply, request: Request):
        result = await texting.reply(request.app.state.db, item_id, new.text) if item_id.isascii() and item_id.isprintable() else "missing"
        if result != "ok":
            raise HTTPException(*{"missing": (404, "Nobody is texted about this item"), "closed": (409, "No question is waiting for an answer")}[result])
        return Response(status_code=204)

    @app.post("/api/recordings", status_code=202)
    async def add_recording(request: Request):
        db = request.app.state.db
        if not db.audio:
            raise HTTPException(503, "Recordings are not switched on")
        if not senders.allow(senders.who(request.headers.get("x-forwarded-for"), request.client.host if request.client else "")):
            raise HTTPException(429, "Too many recordings from you. Send the words as text", {"Retry-After": "3600"})
        async with request.form(max_files=1, max_fields=5, max_part_size=10_000) as form:
            about = dict(form.multi_items())
            file = about.pop("file", None)
            if not isinstance(file, UploadFile):
                raise RequestValidationError([{"loc": ("body", "file"), "msg": "a recording is needed, as a file"}])
            if len(form.multi_items()) != len(about) + 1:
                raise RequestValidationError([{"loc": ("body",), "msg": "a field was sent twice"}])
            try:
                about = NewRecording(**about).model_dump()
            except ValidationError as e:
                raise RequestValidationError([{**x, "loc": ("body", *x["loc"])} for x in e.errors()]) from None
            data, said = await file.read(), file.content_type or ""
        if len(data) > audio.MAX_BYTES:
            raise HTTPException(413, "Too large. 5 MB at most")
        try:
            mime, seconds = await audio.check(data, said)
        except audio.TooLong:
            raise HTTPException(413, "Too long. Two minutes at most") from None
        except audio.Unreadable:
            raise HTTPException(415, "Not a recording that can be read. Send webm, mp4, ogg, wav or mp3") from None
        if not await store.within_budget(db, worker.DAILY_RECORDINGS, "recordings"):
            raise HTTPException(429, "Today's limit for recordings is reached. Send the words as text", {"Retry-After": "3600"})
        return {"id": await store.add_recording(db, data, mime, seconds, audio.ENDING[mime], about)}

    @app.get("/api/items/{item_id}/audio")
    async def get_audio(item_id: str, request: Request):
        found = await store.recording(request.app.state.db, item_id) if item_id.isascii() and item_id.isprintable() else None
        if not found:
            raise HTTPException(404, "No such recording")
        return Response(found[0], media_type=found[1], headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})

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
    async def add_subject(new: NewSubject, request: Request):
        result = await people.open_subject(request.app.state.db, new.itemId, new.look.model_dump(), NAME, s.images_url)
        if result == "missing":
            raise HTTPException(404, "No such item")
        if result == "exists":
            raise HTTPException(409, "This item already has a case")
        return result

    # For a person at the screen. No model decides an arrest. Code makes one by itself in one case only: see people.close_in.
    @app.post("/api/arrests", status_code=201)
    async def add_arrest(new: NewArrest, request: Request):
        result = await people.arrest(request.app.state.db, new.caseId, NAME)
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

    @app.get("/api/logs")
    async def system_logs(request: Request, response: Response):
        if not request.app.state.logs:
            raise HTTPException(503, "The logs are switched off here")
        try:
            lines = await request.app.state.logs.latest()
        except NoLogs as e:
            raise HTTPException(503, str(e), headers={"Retry-After": "10"})
        response.headers["Cache-Control"] = "no-store"
        return {"asOf": store.now_iso(), "logs": lines}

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

    @app.get("/api/reviews")
    async def reviews(request: Request):
        return await review.queue(request.app.state.db)

    @app.post("/api/reviews/{item_id}", status_code=204)
    async def decide_review(item_id: str, d: ReviewDecision, request: Request):
        ok = item_id.isascii() and item_id.isprintable()
        result = await review.decide(request.app.state.db, item_id, d.decision, d.why, NAME, worker.DAILY_ITEMS) if ok else "missing"
        if result != "ok":
            code, says = {"missing": (404, "Nothing about this item needs a person"), "decided": (409, "Already decided"), "cannot": (409, "That can't be chosen for this one"),
                          "limit": (429, "Today's limit for the agents is reached")}[result]
            raise HTTPException(code, says, headers={"Retry-After": "3600"} if code == 429 else None)
        return Response(status_code=204)

    @app.get("/api/releases")
    async def releases(request: Request):
        return await store.waiting_releases(request.app.state.db)

    @app.post("/api/releases/{release_id}", status_code=204)
    async def decide(release_id: str, d: Decision, request: Request):
        ok = release_id.isascii() and release_id.isprintable()
        result = await store.decide_release(request.app.state.db, release_id, d.approve, NAME) if ok else "missing"
        if result != "missing" and release_id.endswith("_local"):  # also when it was decided before: whoever did may have stopped right after
            await people.close_in(request.app.state.db, "itm_" + release_id.removeprefix("rel_").rpartition("_")[0])
        if result == "missing":
            raise HTTPException(404, "No such release")
        if result == "decided":
            raise HTTPException(409, "Already decided")
        return Response(status_code=204)

    return app
