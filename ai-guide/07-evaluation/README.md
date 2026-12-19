# 07 · Evaluation

[Project map](../README.md) · [Benchmark code](../../evaluate.py) · [Recorded results](../../results_release.json) · [Portfolio](../../PORTFOLIO.md)

**Goal** — Measure each stage separately and keep published claims reproducible.

Run `python -m pytest -q` for regression tests. The benchmark command `python evaluate.py` writes results_current.json. Read [the evaluation report](../../EVALUATION.md) for generation, lab and pilot protocols. Set `$env:DENSE="1"` first to include semantic retrieval.

| Measure | Interpretation |
|---|---|
| Macro-F1 | Average class F1 across eight equally weighted classes |
| Anomaly recall | Fraction of simulated fault snapshots flagged |
| Hit@1 and Hit@3 | Whether the intended category appears in the first one or three results |
| Warm p50 and p95 | In-process inference and retrieval, excluding startup, API, SQL and LLM time |

The recorded test uses 160 synthetic snapshots across 16 held-out messages and 14 authored retrieval queries. A label match does not verify the underlying cause. Review generated answers for factual support and safety separately.

**Check changes** — Record dataset version, split, seed, model settings and timing boundaries. Update résumé claims only when backed by a saved run. Keep real and simulated results separate.
