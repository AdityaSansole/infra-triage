# 03 · Machine learning

[Project map](../README.md) · [Models and decisions](../../engine.py) · [Training data](../../data.py) · [Benchmark](../../evaluate.py)

**Goal** — Identify a likely symptom and flag unusual metrics independently.

- `models()` trains a Random Forest using character TF-IDF and four numeric features. The eight labels are normal, crash, image, memory, cpu, disk, permission and network.
- Isolation Forest learns from healthy resource snapshots. A registry failure can have ordinary CPU and memory usage.
- `diagnose()` combines the vote, anomaly flag and retrieval match. Severity comes from rules. The forest vote is uncalibrated.

**Known weakness** — The recorded run caught 10 of 20 high-CPU examples with the classifier. Isolation Forest flagged 51 of 140 simulated faults. These scores measure different tasks.

A [comparison](../../comparison.json) covers text-only, metrics-only and combined classifiers on identical splits. With missing metrics, `partial_review()` requires agreement between the text forest and retrieval before showing a source. It leaves the case in review. Tune thresholds on validation data and reserve an untouched test set. If adding a class, update the generator, source notes, evaluation queries and tests together.
