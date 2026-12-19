"""Exercise the real ASGI endpoints concurrently with synthetic readings only."""
import asyncio
from datetime import datetime, timedelta, timezone
from statistics import median
from time import monotonic, perf_counter

import httpx
from copilot.__main__ import build
from triage.live import Monitor


async def benchmark(rounds=250, clients=4):
    host = Monitor()
    app = build(host, {}, "benchmark")
    times = []
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)

    async def read(client, expected):
        before = perf_counter()
        response = await client.get("/status")
        response.raise_for_status()
        if response.json()["reading"]["time"] != expected:
            raise RuntimeError("Missing or stale reading")
        times.append(1000 * (perf_counter() - before))

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                 base_url="http://test", headers={"Authorization": "Bearer benchmark"}) as client:
        for i in range(rounds):
            stamp = (start + timedelta(seconds=i * 5)).isoformat()
            host.record(dict(time=stamp, cpu=60 + i % 40, disk=20, memory=50), monotonic())
            await asyncio.gather(*(read(client, stamp) for _ in range(clients)))
    return dict(requests=len(times), concurrency=clients, median_ms=round(median(times), 2),
                p95_ms=round(sorted(times)[(95 * len(times) - 1) // 100], 2))


if __name__ == "__main__":
    print(asyncio.run(benchmark()))
