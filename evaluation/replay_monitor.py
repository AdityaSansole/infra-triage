"""Accelerated incident lifecycle check. No Docker, OS logs or real clock waits."""
from datetime import datetime, timedelta, timezone
from time import perf_counter

from triage.live import Monitor


def replay(samples=17280):
    host = Monitor()
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    opened = recovered = 0
    for i in range(samples):
        when = (start + timedelta(seconds=i * 5)).isoformat()
        high = (i % 60) < 10
        before = bool(host.active)
        host.record(dict(time=when, cpu=95 if high else 30, memory=50, disk=70), i * 5)
        opened += int(not before and bool(host.active))
        recovered += int(before and not host.active)
        if i % 60 == 8:
            host.failures([(i, when, f"demo-{i}", "failed")])
    items = host.incident_list()
    return dict(samples=samples, opened=opened, recovered=recovered,
                readings=len(host.history), events=len(host.events),
                incidents=len(items), max_timeline=max(len(i["timeline"]) for i in items))


if __name__ == "__main__":
    start = perf_counter()
    print(replay(), "elapsed seconds", round(perf_counter() - start, 2))
