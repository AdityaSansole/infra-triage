"""Replay private snapshots locally. Export counts only, never raw messages."""
import json
from pathlib import Path
from triage.engine import partial_review, search
from evaluation.verify_answers import UNKNOWN


def replay(rows):
    partial = [r for r in rows if any(r[k] is None for k in ("cpu", "memory", "disk"))]
    outcome = {"method": "dense" if search().dense else "lexical",
               "partial_cases": len(partial), "correct": 0, "incorrect": 0, "deferred": 0}
    for r in partial:
        missing = [k for k in ("cpu", "memory", "disk") if r[k] is None]
        answer = partial_review(r["message"], missing)
        guess = answer.get("suggestion")
        key = "deferred" if not guess else "correct" if guess == r["label"] else "incorrect"
        outcome[key] += 1
    outcome["unknown"] = len(UNKNOWN)
    outcome["unknown_deferred"] = sum(partial_review(q, ["disk"])["source"] is None for q in UNKNOWN)
    return outcome


if __name__ == "__main__":
    records = [json.loads(line) for line in Path("private/reviewed.jsonl").read_text().splitlines() if line]
    print(json.dumps(replay(records), indent=2))
