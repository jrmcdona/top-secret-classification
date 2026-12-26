"""Runs one agent: python -m dragnet intake

LOCAL=true python -m dragnet all runs the API and every agent together in one process, with nothing saved.
"""
import asyncio
import logging
import signal
import sys

from . import tracing
from .agents import AGENTS
from .settings import Settings
from .worker import run

log = logging.getLogger("dragnet")


async def main(name: str) -> None:
    s = Settings.from_env()
    tracing.start(name)
    db, llm = s.database(), s.models()
    await db.open()
    await llm.open()
    jobs = [asyncio.create_task(run(db, n, AGENTS[n], llm)) for n in (AGENTS if name == "all" else [name])]
    if name == "all":
        import uvicorn

        from .app import create_app
        jobs.append(asyncio.create_task(uvicorn.Server(uvicorn.Config(create_app(s, db), host="0.0.0.0", port=8080)).serve()))
    log.info("%s is awake", name)
    try:  # Azure sends SIGTERM first. Stopping the job lets it give its item back.
        asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, lambda: [j.cancel() for j in jobs])
    except NotImplementedError:
        pass  # Windows
    try:
        await asyncio.wait(jobs, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for j in jobs:
            j.cancel()
        await asyncio.gather(*jobs, return_exceptions=True)
        await llm.close()
        await db.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    logging.getLogger("azure").setLevel(logging.WARNING)
    if len(sys.argv) != 2 or sys.argv[1] not in (*AGENTS, "all"):
        sys.exit(f"Usage: python -m dragnet {'|'.join(AGENTS)}|all")
    asyncio.run(main(sys.argv[1]))