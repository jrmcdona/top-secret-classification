"""How well Face Match tells the twenty apart. It asks the real agent's question with the pictures in Azure, so it calls a real model and costs a cent or two.
It isn't part of `npm run evals`.

    az login, then:  AI_ENDPOINT=https://<resource>.services.ai.azure.com IMAGES_URL=https://<account>.blob.core.windows.net/subjects python evals/faces.py

Each person's known good photo is compared with their own still, and with the stills of two others. Nothing was tuned on these pairs, but they are few.
"""
import asyncio
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from dragnet import cameras, prompts
from dragnet.agents import Match
from dragnet.llm import FACES, Foundry, ModelFailed


class Once:
    """Signs in once. On a developer's machine each sign-in takes seconds."""

    def __init__(self, who, token):
        self.token, self.close = token, who.close

    async def get_token(self, scope: str):
        return self.token


PAIRS = [(n, (n - 1 + by) % 20 + 1) for by in (0, 7, 12) for n in range(1, 21)]


async def main() -> None:
    if not (os.environ.get("AI_ENDPOINT") and os.environ.get("IMAGES_URL")):
        sys.exit("Set AI_ENDPOINT and IMAGES_URL first")
    llm, gate = Foundry(os.environ["AI_ENDPOINT"]), asyncio.Semaphore(6)  # few at a time: the agents in Azure use the same models
    await llm.open()
    llm.who = Once(llm.who, await llm.who.get_token("https://cognitiveservices.azure.com/.default"))

    async def one(a: int, b: int):
        async with gate:
            t = time.perf_counter()
            try:
                m, model = await llm.ask(FACES, prompts.FACES, {}, Match, pictures=(cameras.picture(a, "face"), cameras.picture(b, "still")))
                return a, b, m.same, model, time.perf_counter() - t
            except ModelFailed as e:
                return a, b, None, str(e), time.perf_counter() - t
    rows = await asyncio.gather(*(one(*p) for p in PAIRS))
    await llm.close()
    for name, some in (("the same person", [r for r in rows if r[0] == r[1]]), ("somebody else", [r for r in rows if r[0] != r[1]])):
        strong = [r for r in some if (r[2] or 0) >= cameras.STRONG]
        odd = [r for r in some if r[2] is None or (r[2] >= cameras.STRONG) != (r[0] == r[1])]
        print(f"{name}: a strong match in {len(strong)} of {len(some)}, no answer in {sum(r[2] is None for r in some)}. Wrong: {[r[:3] for r in odd]}")
    print(f"half took less than {sorted(r[4] for r in rows)[len(rows) // 2]:.1f} s, the slowest {max(r[4] for r in rows):.1f} s. Answered by: { {m: sum(r[3] == m for r in rows) for m in dict.fromkeys(r[3] for r in rows)} }")


asyncio.run(main())
