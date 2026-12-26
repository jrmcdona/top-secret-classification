"""Sends 3,000 tips, 40 at a time, and prints the ids and how long each took. A process of its own, so that it doesn't slow down the server it measures."""
import asyncio
import json
import sys
import time

import httpx


async def main(url: str):
    gate, slow = asyncio.Semaphore(40), []
    async with httpx.AsyncClient(base_url=url, timeout=60, limits=httpx.Limits(max_connections=40)) as http:
        async def send(i):
            text = f"He has a gun at pump {i}." if i % 100 == 99 else f"A quiet man at table {i}."
            async with gate:
                t = time.perf_counter()
                r = await http.post("/api/items", json={"channel": "web", "text": text})
                slow.append(time.perf_counter() - t)
            assert r.status_code == 202
            return r.json()["id"]
        ids = await asyncio.gather(*(send(i) for i in range(3000)))
    print(json.dumps({"ids": ids, "slow": sorted(slow)}))

if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
