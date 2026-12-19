"""Run from the repository root. No network or LLM required for the baseline."""
import json
import time
from pathlib import Path
import numpy as np
from sklearn.metrics import classification_report, average_precision_score, f1_score
from sklearn.dummy import DummyClassifier
from triage.engine import models, search, diagnose, Search
from triage.data import samples, METRICS

queries = {
    "crash": ["pod stuck restarting", "application keeps exiting on boot"],
    "image": ["registry cannot fetch image", "unable to download container tag"],
    "memory": ["out of memory kill", "RAM ceiling exceeded"],
    "cpu": ["CPU throttled", "processor time quota saturated"],
    "network": ["connection refused by service", "no endpoints for backend"],
    "disk": ["filesystem full", "writes fail with ENOSPC"],
    "permission": ["access denied", "SELinux blocks file read"],
}


def retrieval(index):
    ranks = {}
    for key, prompts in queries.items():
        for query in prompts:
            ranked = index.rank(query)
            ranks[query] = next((i for i, (doc, score) in enumerate(ranked, 1)
                                 if doc["category"] == key and score > 0), 0)
    return dict(hit1=sum(r == 1 for r in ranks.values()), hit3=sum(0 < r <= 3 for r in ranks.values()),
                n=len(ranks), ranks=ranks)


if __name__ == "__main__":
    train, test = samples(), samples(True, 20)
    clf, iso = models()
    dummy = DummyClassifier(strategy="most_frequent").fit(train, train.label)
    truth = test.label != "normal"
    preds = clf.predict(test)
    scores = -iso.score_samples(test[METRICS])
    flagged = iso.predict(test[METRICS]) == -1
    report = dict(train=len(train), test=len(test), templates=test.message.nunique(),
                  dummy_macro_f1=f1_score(test.label, dummy.predict(test), average="macro"),
                  classifier=classification_report(test.label, preds, output_dict=True, zero_division=0),
                  anomaly=dict(average_precision=average_precision_score(truth, scores),
                               prevalence=float(truth.mean()), false_positive_rate=float(flagged[~truth].mean()),
                               recall=float(flagged[truth].mean())),
                  lexical=retrieval(Search()))
    if search().dense:
        report["semantic"] = retrieval(search())
    durations, accepted, correct = [], 0, 0
    for i in test.index:
        t = time.perf_counter()
        result = diagnose(test.loc[[i]])
        durations.append(1000 * (time.perf_counter() - t))
        if result["source"]:
            accepted += 1
            correct += int(result["source"]["category"] == test.label[i])
    report.update(hypotheses=accepted, label_matches=correct,
                  warm_ms_p50_p95=np.percentile(durations, [50, 95]).tolist())
    Path("results/results_current.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    print(json.dumps(report, indent=2))
