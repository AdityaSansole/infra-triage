"""Report blind spots on independent lab observations without exporting log text."""
import json
from pathlib import Path

from evaluation.compare_models import lab_rows, build, compare
from triage.data import samples, METRICS
from triage.engine import models


def evaluate(path):
    rows = lab_rows(path)
    train = samples()
    report = compare(path)
    # These offline text baselines can run even when production triage defers.
    report["text_only_all_runs"] = {}
    for model in ("forest", "logistic"):
        classifier = build(model, "text").fit(train[["message"]], train.label)
        predicted = classifier.predict(rows[["message"]])
        report["text_only_all_runs"][model] = {
            "correct": int((predicted == rows.label).sum()),
            "total": len(rows),
            "errors": [{"expected": truth, "predicted": guess}
                       for truth, guess in zip(rows.label, predicted) if truth != guess],
        }
    complete = rows.dropna(subset=METRICS)
    report["missing_by_field"] = {name: int(rows[name].isna().sum()) for name in METRICS}
    report["anomaly"] = None
    if len(complete):
        _, detector = models()
        flagged = detector.predict(complete[METRICS]) == -1
        faults = (complete.label != "normal").to_numpy()
        report["anomaly"] = dict(faults=int(faults.sum()), detected=int((flagged & faults).sum()),
                                 controls=int((~faults).sum()), false_alerts=int((flagged & ~faults).sum()))
    return report


if __name__ == "__main__":
    summary = evaluate(Path("private/reviewed.jsonl"))
    print(json.dumps(summary, indent=2))
