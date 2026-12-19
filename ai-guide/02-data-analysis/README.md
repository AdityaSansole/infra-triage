# 02 · Data analysis

[Project map](../README.md) · [Generator](../../data.py) · [EDA](../../eda.py) · [PostgreSQL queries](../../analysis.sql)

**Goal** — Find recurring symptoms and identify weaknesses in the dataset before training.

Run `python eda.py` from the project root. Inspect missing values, duplicate rows, message frequency, medians and Spearman correlations. This command also reads local case history when available. Keep its output private.

The generator uses two training and two held-out messages per class. Numeric variation produces many rows with the same text. Count distinct templates as well as rows. Local history uses model predictions as labels, so it cannot serve as independently verified ground truth.

**Check changes** — Separate simulated and real sources, record measurement units and group repeat observations into episodes before counting outages. The SQL query currently counts snapshots by ingestion hour. For real evaluation retain a run ID, workload, timestamp, injected change and verified recovery.
