"""Compares the marks of the rules alone with those of the rules and the classification agent. It runs the real agent from
backend/dragnet/agents.py, so it calls real models, costs a little, and isn't part of `npm run evals`.

    az login, then:  AI_ENDPOINT=https://<resource>.services.ai.azure.com python evals/marks.py [--runs 3]
    python evals/marks.py --rules      the rules alone. Free

The 27 items have no split, and whoever wrote the prompt had seen some of them. So a good score here is flattering. Don't tune the prompt on them.
"""
import asyncio
import json
import os
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from dragnet import store, worker
from dragnet.agents import classify
from dragnet.db import Memory
from dragnet.llm import Foundry
from dragnet.rules.classify import LEVELS

CHANNEL = {"inbox": "email", "docs": "document", "calls": "phone", "tips": "web", "stations": "email"}


async def one(gate, llm, n: int, text: str, want: str, name: str | None = None, source: str | None = None) -> dict:
    async with gate:
        db, source = Memory(), source or "tips"
        i = await store.add_item(db, {"channel": CHANNEL[source], "text": text}, source)
        await worker.work_one(db)
        d = await db.get("items", i, i)
        ruled, t = d["mark"]["level"], time.perf_counter()
        if llm:
            r = await classify(db, d, llm)
            return {"n": n, "want": want, "ruled": ruled, "final": r.changes.get("mark", d["mark"])["level"], "record": r.record, "s": time.perf_counter() - t}
        return {"n": n, "want": want, "ruled": ruled, "final": ruled, "record": {}, "s": 0.0}


def score(rows: list[dict], which: str) -> str:
    off = Counter((LEVELS.index(r[which]) > LEVELS.index(r["want"])) - (LEVELS.index(r[which]) < LEVELS.index(r["want"])) for r in rows)
    return f"{off[0]} of {len(rows)} right, {off[-1]} too low, {off[1]} too high"


async def main() -> None:
    marks = json.loads(subprocess.run(["node", str(ROOT / "evals/marks.mjs")], capture_output=True, check=True).stdout)
    alone, runs = "--rules" in sys.argv, int(sys.argv[sys.argv.index("--runs") + 1]) if "--runs" in sys.argv else 3
    if not alone and not os.environ.get("AI_ENDPOINT"):
        sys.exit("Set AI_ENDPOINT first, or use --rules")
    llm, gate = None if alone else Foundry(os.environ["AI_ENDPOINT"]), asyncio.Semaphore(4)
    if llm:
        await llm.open()
    try:
        rows = await asyncio.gather(*(one(gate, llm, n, *m) for _ in range(1 if alone else runs) for n, m in enumerate(marks)))
    finally:
        if llm:
            await llm.close()
    print(f"{len(marks)} items{'' if alone else f', {runs} runs each'}\nRules alone:      {score(rows, 'ruled')}")
    if alone:
        return
    print(f"Rules and agent:  {score(rows, 'final')}")
    slow = sorted(r["s"] for r in rows)
    print(f"Raised: {sum(r['record'].get('raised', False) for r in rows)}. No answer: {sum('error' in r['record'] for r in rows)}. Invented quotes dropped: {sum(r['record'].get('dropped', 0) for r in rows)}. "
          f"Seconds: {slow[len(slow) // 2]:.1f} median, {slow[-1]:.1f} slowest")
    wrong = Counter((r["n"], r["want"], r["final"]) for r in rows if r["final"] != r["want"])
    for (n, want, got), times in sorted(wrong.items()):
        print(f"  MISS {times} of {runs}: wanted {want}, got {got}: {marks[n][0]}")


asyncio.run(main())
