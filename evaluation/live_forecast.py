"""Measure forward-only next-reading alert performance without saving process names."""
import argparse
import time

import psutil
from copilot.analysis import projections
from triage.live import LIMITS, Sampler


def score(rows):
    counts = dict(hits=0, missed=0, false_alerts=0, quiet=0)
    for i in range(24, len(rows)):
        projected = dict(projections(rows[max(0, i - 60):i]))
        for key, limit in LIMITS.items():
            if rows[i-1][key] >= limit:
                continue
            predicted = projected.get(key, 999) <= 5
            actual = rows[i][key] >= limit
            label = (("quiet", "false_alerts"), ("missed", "hits"))[actual][predicted]
            counts[label] += 1
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--samples", type=int, default=720)
    args = parser.parse_args()
    sampler = Sampler()
    rows = []
    proc = psutil.Process()
    start = time.monotonic()
    for n in range(args.samples):
        time.sleep(max(0, start + n * 5 - time.monotonic()))
        row = sampler.sample()
        rows.append({k: row[k] for k in ("time", *LIMITS)})
    print(len(rows), score(rows), "RSS MiB", round(proc.memory_info().rss / 2**20, 1))
