"""Record a human decision against an existing private lab capture."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from triage.masking import clean
from infrastructure.capture_trial import matches, LABELS, SCENARIO_TARGETS


def read_trial(root, run_id):
    if not re.fullmatch("[0-9a-f]{32}", run_id):
        raise ValueError("Use the capture's run ID.")
    trial = json.loads((root / "phase3b" / "captures" / f"{run_id}.json").read_text(encoding="utf8"))
    if (trial["run_id"] != run_id or trial["scenario"] not in SCENARIO_TARGETS
            or trial["expected"] != LABELS[int(trial["scenario"][:2])]):
        raise ValueError("Inconsistent capture metadata.")
    return trial


def review(root, run_id, decision, reason, recovery=None):
    trial = read_trial(root, run_id)
    obs = trial["observation"]
    label = trial["expected"]
    if not reason.strip() or decision not in ("accept", "reject"):
        raise ValueError("Record the decision and reason.")
    if decision == "accept":
        if not matches(label, obs, trial.get("endpoint_mismatch", False)):
            raise ValueError("Evidence does not confirm the injected fault.")
        if label != "normal":
            if not recovery:
                raise ValueError("Provide a fresh healthy recovery capture.")
            control = read_trial(root, recovery)
            if (control["expected"] != "normal" or not matches("normal", control["observation"])
                    or control["pod_uid"] == trial["pod_uid"]
                    or datetime.fromisoformat(control["observed_utc"]) <= datetime.fromisoformat(trial["observed_utc"])):
                raise ValueError("Recovery requires a later, independent healthy control.")
    journal = root / "phase3b" / "reviews.jsonl"
    data = root / "reviewed.jsonl"
    for path in (journal, data):
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            if not line.strip():
                continue
            old = json.loads(line)
            if old["run_id"] == run_id:
                raise ValueError("Run already reviewed.")
            if (decision == "accept" and old.get("decision") == "accept"
                    and old.get("pod_uid") == trial["pod_uid"]):
                raise ValueError("An accepted snapshot already represents this pod.")
    entry = dict(run_id=run_id, observed_utc=trial["observed_utc"], scenario=trial["scenario"],
                 pod_uid=trial["pod_uid"], decision=decision, reason=clean(reason), recovery=recovery,
                 reviewed_utc=datetime.now(timezone.utc).isoformat())
    if decision == "accept":
        snap = obs["snapshot"]
        row = {k: snap[k] for k in ("cpu", "memory", "disk", "restarts")}
        row.update(run_id=run_id, label=label, message=clean(snap["message"]))
        with data.open("a", encoding="utf8") as out:
            out.write(json.dumps(row, allow_nan=False) + "\n")
    with journal.open("a", encoding="utf8") as out:
        out.write(json.dumps(entry) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_id")
    parser.add_argument("decision", choices=("accept", "reject"))
    parser.add_argument("--reason", required=True)
    parser.add_argument("--recovery")
    args = parser.parse_args()
    review(ROOT / "private", args.run_id, args.decision, args.reason, args.recovery)
    print("Recorded", args.decision, args.run_id)
