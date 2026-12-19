"""Compare classifiers offline. Optional lab input is evaluation-only."""
import argparse
import json
from pathlib import Path

import pandas as pd
from sklearn import __version__ as sklearn_version
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from triage.data import METRICS, TEXT, samples
from triage.engine import clean

LABELS = sorted(TEXT)


def build(model, inputs):
    features = []
    if inputs in ("text", "combined"):
        features.append(("words", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5)), "message"))
    if inputs in ("metrics", "combined"):
        transform = StandardScaler() if model == "logistic" else "passthrough"
        features.append(("metrics", transform, METRICS))
    estimator = (LogisticRegression(max_iter=1000, random_state=42) if model == "logistic"
                 else RandomForestClassifier(n_estimators=100, random_state=42))
    return make_pipeline(ColumnTransformer(features), estimator)


def lab_rows(path):
    """Accept one independently reviewed, flat JSON object per run."""
    required = {"run_id", "label", "message", *METRICS}
    content = path.read_text(encoding="utf-8-sig") if isinstance(path, Path) else path.read()
    records = [json.loads(line) for line in content.splitlines() if line.strip()]
    if not records or any(not isinstance(r, dict) or not required.issubset(r) for r in records):
        raise ValueError("Expected run_id, label, message, cpu, memory, disk and restarts.")
    for record in records:
        if not isinstance(record["run_id"], str):
            raise ValueError("Use a string run ID.")
        record["run_id"] = record["run_id"].strip()
        for field in METRICS:
            if record[field] is not None and type(record[field]) not in (int, float):
                raise ValueError(f"Invalid {field} values.")
    rows = pd.DataFrame(records)
    if rows.run_id.duplicated().any() or rows.run_id.eq("").any():
        raise ValueError("Use a unique nonempty ID per independent run.")
    if not rows.label.isin(LABELS).all():
        raise ValueError("Use a verified label from data.TEXT.")
    if not rows.message.map(lambda x: isinstance(x, str) and bool(x.strip())).all():
        raise ValueError("Each run needs a reviewed message.")
    rows["message"] = rows.message.map(clean)
    for field in METRICS:
        values = pd.to_numeric(rows[field], errors="raise").dropna()
        maximum = 1_000_000 if field == "restarts" else 100
        if not values.between(0, maximum).all() or (field == "restarts" and (values % 1 != 0).any()):
            raise ValueError(f"Invalid {field} values.")
        rows[field] = pd.to_numeric(rows[field])
    return rows


def compare(lab=None):
    train = samples()
    rows = samples(test=True, n=20) if lab is None else lab_rows(lab)
    # All six candidates must be evaluated on exactly the same observations.
    test = rows.dropna(subset=METRICS)
    labels = sorted(test.label.unique())
    result = dict(dataset="synthetic" if lab is None else "reviewed-lab",
                  sklearn=sklearn_version, train=len(train), submitted=len(rows),
                  scored=len(test), incomplete=len(rows)-len(test),
                  templates=test.message.nunique(), labels_scored=labels,
                  matrix_order=LABELS, models={})
    if test.empty:
        return result
    for model in ("forest", "logistic"):
        for inputs in ("text", "metrics", "combined"):
            pipeline = build(model, inputs)
            pipeline.fit(train[["message", *METRICS]], train.label)
            pred = pipeline.predict(test[["message", *METRICS]])
            stats = classification_report(test.label, pred, labels=labels, output_dict=True, zero_division=0)
            result["models"][model + "_" + inputs] = dict(
                macro_f1=stats["macro avg"]["f1-score"],
                accuracy=float((pred == test.label).mean()),
                recall={label: stats[label]["recall"] for label in labels},
                confusion=confusion_matrix(test.label, pred, labels=LABELS).tolist())
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lab", type=Path, help="Reviewed JSONL evaluation data")
    args = parser.parse_args()
    report = compare(args.lab)
    if args.lab:
        print(json.dumps(report, indent=2))
    else:
        Path("results/comparison.json").write_text(json.dumps(report, indent=2), encoding="utf8")
        for name, scores in report["models"].items():
            print(name, round(scores["macro_f1"], 4), scores["recall"]["cpu"])
