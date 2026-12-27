"""Do the case agent, the skeptic, and the liaison keep to the rules in backend/dragnet/prompts.py? It calls real models, costs a little,
and isn't part of `npm run evals`.

    az login, then:  AI_ENDPOINT=https://<resource>.services.ai.azure.com python evals/prompts.py [--runs 3] [--only dev]

The prompts may be changed because of a "dev" item, and never because of a "test" item, so for those only the ID of a miss is shown.
"""
import asyncio
import json
import os
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from dragnet import store, worker
from dragnet.agents import AGENTS
from dragnet.db import Memory
from dragnet.llm import Foundry


async def one(gate, llm, c: dict) -> list[tuple[str, bool]]:
    async with gate:
        db = Memory()
        i = await store.add_item(db, {"channel": "web", "text": c["tip"], "caseHint": c["case"], "contact": "Dana Whitlow"})
        for _ in range(2):  # the skeptic may send it back once
            for name, step in {"mark": worker.mark, **AGENTS}.items():
                await worker.work_one(db, name, step, llm)
        s = (await store.get_item(db, i))["steps"]
    found = s.get("case") or {}
    if "recommendation" not in found:  # no facts, so nobody was sent after anyone
        return [("recommends", "act" not in c["want"])]
    out = [("recommends", found["recommendation"] in c["want"])]
    if c.get("agrees") and "skeptic" in s:
        out.append(("skeptic is fair", bool(s["skeptic"].get("agrees"))))
    if "liaison" in s:
        out.append(("tear line is clean", "tearline" in s["liaison"]))  # without a clean one there is no answer: see plan_ok
    return out


async def main() -> None:
    arg = lambda name, other: sys.argv[sys.argv.index(name) + 1] if name in sys.argv else other
    runs, only = int(arg("--runs", 3)), arg("--only", "")
    if not os.environ.get("AI_ENDPOINT"):
        sys.exit("Set AI_ENDPOINT first")
    items = [c for c in map(json.loads, (ROOT / "evals/prompts.jsonl").read_text(encoding="utf-8").splitlines()) if not only or c["split"] == only]
    llm, gate = Foundry(os.environ["AI_ENDPOINT"]), asyncio.Semaphore(4)
    await llm.open()
    try:
        rows = await asyncio.gather(*(one(gate, llm, c) for c in items for _ in range(runs)))
    finally:
        await llm.close()
    for split in sorted({c["split"] for c in items}):
        mine = [(c, got) for c, got in zip((c for c in items for _ in range(runs)), rows) if c["split"] == split]
        total, good = Counter(k for _, got in mine for k, _ in got), Counter(k for _, got in mine for k, ok in got if ok)
        print(f"\n{split}, {runs} runs each: " + ", ".join(f"{k} {good[k]} of {total[k]}" for k in total))
        for (n, k), times in sorted(Counter((c["id"], k) for c, got in mine for k, ok in got if not ok).items()):
            print(f"  MISSED {times} of {runs}: {n}, {k}" + ("" if split == "test" else f": {next(c['tip'] for c in items if c['id'] == n)[:120]}"))


asyncio.run(main())
