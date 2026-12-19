"""Compare a short trend against the original forecast on the same local readings."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import time

import psutil
from copilot.pressure import predicted as model_alert
from copilot.analysis import memory_rebound, projections
from triage.live import LIMITS, Sampler


def score(rows, *, short=True, start=24, proximity=False, rebound=True, learned=False):
    counts = dict(hits=0, missed=0, false_alerts=0, quiet=0)
    for i in range(max(24, start), len(rows)):
        window = rows[max(0, i - 60):i+1]
        times = [datetime.fromisoformat(r["time"]) for r in window[-25:]]
        if any(not 0 < (b-a).total_seconds() <= 12 for a, b in zip(times, times[1:])):
            continue
        elapsed = (times[-1] - times[-2]).total_seconds()
        projected = {} if proximity else dict(projections(window[:-1], short=short))
        for key, limit in LIMITS.items():
            if rows[i-1][key] >= limit:
                continue
            predicted = projected.get(key, float("inf")) <= elapsed
            if rebound and key == "memory" and memory_rebound(window[:-1]):
                predicted = True
            if learned and key == "memory" and model_alert(window[:-1]):
                predicted = True
            if proximity:
                predicted = rows[i-1][key] >= limit - 2
            actual = rows[i][key] >= limit
            label = (("quiet", "false_alerts"), ("missed", "hits"))[actual][predicted]
            counts[label] += 1
    return counts


def compare(rows, start=24):
    return dict(readings=len(rows), first_target=max(24, start),
                original=score(rows, short=False, start=start, rebound=False),
                combined=score(rows, start=start, rebound=False),
                with_rebound=score(rows, start=start),
                learned_only=score(rows, start=start, rebound=False, learned=True),
                learned_and_rebound=score(rows, start=start, learned=True),
                proximity_baseline=score(rows, start=start, proximity=True))


def collect(n):
    sampler = Sampler()
    proc = psutil.Process()
    start = time.monotonic()
    rows = []
    for i in range(n):
        time.sleep(max(0, start + i * 5 - time.monotonic()))
        row = sampler.sample()
        rows.append({k: row[k] for k in ("time", *LIMITS)})
    print("RSS MiB", round(proc.memory_info().rss / 2**20, 1))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--samples", type=int, default=720)
    parser.add_argument("--input", type=Path, help="Local JSONL aggregate samples")
    parser.add_argument("--start", type=int, default=24, help="First target index, zero-based")
    args = parser.parse_args()
    if args.input:
        rows = [json.loads(line) for line in args.input.read_text(encoding="utf8").splitlines()]
    else:
        rows = collect(args.samples)
    print(json.dumps(compare(rows, args.start), indent=2))
