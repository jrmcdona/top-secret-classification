"""How well the rules and intake find danger, and how often they cry wolf. It runs the real agent from backend/dragnet/agents.py,
so it calls real models, costs a little, and isn't part of `npm run evals`.

    az login, then:  AI_ENDPOINT=https://<resource>.services.ai.azure.com python evals/danger.py [--runs 3] [--only dev]

The items are in danger.jsonl and cases.jsonl. The prompt may be changed because of a "dev" item, and never because of a "test" item,
so for those only the ID of a miss is shown.
"""
import asyncio
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from dragnet import store, worker
from dragnet.agents import intake
from dragnet.db import Memory
from dragnet.llm import Foundry


class Once:
    """Signs in once. On a developer's machine each sign-in takes seconds."""

    def __init__(self, who, token):
        self.token, self.close = token, who.close

    async def get_token(self, scope: str):
        return self.token


async def one(gate, llm, c: dict) -> dict:
    async with gate:
        db = Memory()
        i = await store.add_item(db, {"channel": c["item"].get("channel") or "web", "text": c["item"]["text"], "subject": c["item"].get("subject")})
        await worker.work_one(db)
        d = await db.get("items", i, i)
        rules, t = d["route"]["alert"], time.perf_counter()
        if not d["next"]:  # it goes to a person or to the files, and no agent reads it
            return {**c, "rules": rules, "both": rules, "error": None, "s": 0.0}
        r = (await intake(db, d, llm)).record
        return {**c, "rules": rules, "both": rules or bool(r.get("danger")), "error": r.get("error"), "s": time.perf_counter() - t}


def score(rows: list[dict], which: str) -> str:
    bad, fine = [r for r in rows if r["expect"]["alert"]], [r for r in rows if not r["expect"]["alert"]]
    return f"found {sum(r[which] for r in bad)} of {len(bad)} dangers, {sum(r[which] for r in fine)} false alarms in {len(fine)}"


async def main() -> None:
    arg = lambda name, other: sys.argv[sys.argv.index(name) + 1] if name in sys.argv else other
    runs, only = int(arg("--runs", 3)), arg("--only", "")
    if not os.environ.get("AI_ENDPOINT"):
        sys.exit("Set AI_ENDPOINT first")
    items = [{**json.loads(line), "set": name} for name in ("danger", "cases") for line in (ROOT / f"evals/{name}.jsonl").read_text(encoding="utf-8").splitlines()]
    items = [c for c in items if c["item"].get("text") and (not only or c["split"] == only)]
    llm, gate = Foundry(os.environ["AI_ENDPOINT"]), asyncio.Semaphore(8)
    await llm.open()
    llm.who = Once(llm.who, await llm.who.get_token("https://cognitiveservices.azure.com/.default"))
    try:
        rows = await asyncio.gather(*(one(gate, llm, c) for _ in range(runs) for c in items))
    finally:
        await llm.close()
    for key in sorted({(r["set"], r["split"]) for r in rows}):
        some = [r for r in rows if (r["set"], r["split"]) == key]
        print(f"\n{key[0]}.jsonl, {key[1]}: {len(some) // runs} items, {runs} runs each\n  Rules alone:       {score(some, 'rules')}\n  Rules and intake:  {score(some, 'both')}")
        for (n, want), times in sorted(Counter((r["id"], r["expect"]["alert"]) for r in some if r["both"] != r["expect"]["alert"]).items()):
            text = "" if key[1] == "test" else ": " + next(r["item"]["text"] for r in some if r["id"] == n)[:150]
            print(f"  {'MISSED' if want else 'FALSE ALARM'} {times} of {runs}: {n}{text}")
    slow = sorted(r["s"] for r in rows if r["s"])
    print(f"\nNo answer: {sum(bool(r['error']) for r in rows)}. Seconds: {slow[len(slow) // 2]:.1f} median, {slow[-1]:.1f} slowest")


asyncio.run(main())
