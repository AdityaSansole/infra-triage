# Infra Triage project handoff

[Current Codex and Antigravity assignments and review log](../ANTIGRAVITY.md)

Infra Triage helps a support engineer decide what to check next when a Linux host or Kubernetes workload fails. It analyzes one snapshot at a time. A predicted category is a hypothesis. An engineer verifies the cause and decides whether to act.

## Choose the task

| If you want to work on… | Read first |
|---|---|
| Linux logs, Kubernetes events or missing metrics | [01 · Collection](01-collection/README.md) |
| Datasets, cleaning, charts or SQL analysis | [02 · Data analysis](02-data-analysis/README.md) |
| Classification, anomalies or severity | [03 · Machine learning](03-machine-learning/README.md) |
| Documentation, embeddings, citations or Ollama | [04 · Retrieval and generation](04-retrieval/README.md) |
| API requests, validation or case storage | [05 · Backend and database](05-backend/README.md) |
| Dashboard controls, trends or incident details | [06 · Dashboard](06-dashboard/README.md) |
| Tests, benchmarks or résumé claims | [07 · Evaluation](07-evaluation/README.md) |
| Local setup, containers or cluster deployment | [08 · Deployment](08-deployment/README.md) |

## Trace one case

Run commands from the project root, the folder containing `api.py`. Follow the [main README](../README.md) for setup. Use this example in the FastAPI docs under POST /triage.

```json
{"source":"lab/demo","message":"OOMKilled memory limit","cpu":42,"memory":98,"disk":56,"restarts":3}
```

1. `api.py` validates and masks the snapshot.
2. `engine.py` predicts a class, checks for anomalies and compares the top documentation match with the prediction.
3. A supported hypothesis includes a source and a suggested check. An uncertain case goes to review. Optional generation adds a draft.
4. The API stores evidence and results together. `dashboard.py` reads them through GET /history.

## State of the project

The [release evaluation](../EVALUATION.md) covers the 14-note corpus, local Qwen, the text-only review path and the tested PostgreSQL deployment. [Phase 3B](../ANTIGRAVITY_PHASE3B_REPORT.md) records live Kubernetes and Linux experiments. Follow the [demo](../DEMO.md) to reproduce deployment checks.

The initial two-case exercise is complete. The [follow-up study](../EVALUATION.md#human-pilot) needs independent reviewers. Keep participant records private and separate from automated test outputs.

## When continuing work

Read the relevant guide and current implementation first. Keep changes scoped to the request. Run `python -m pytest -q` after code changes. Keep private logs, secrets and local databases out of commits. Never execute model-generated instructions. Update the relevant guide when behavior changes and record what was tested, what remains unverified and the next useful step.
