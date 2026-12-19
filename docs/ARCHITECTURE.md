[Infra Triage](../README.md)

# System architecture

Infra Triage processes one snapshot per request. Collection runs separately from the API. The dashboard reads stored observations and sends new ones through [FastAPI](API.md). The API needs no cluster credentials.

## What happens inside

```mermaid
flowchart LR
  A[Journal + psutil] --> C[Reviewed snapshot]
  B[Pod status + logs + events + supplied metrics] --> C
  C --> D[FastAPI validation and masking]
  U[Streamlit or replay] --> D
  D --> E[Combined or text-only Random Forest]
  D --> F[Isolation Forest on complete rows]
  D --> G[TF-IDF or MiniLM + FAISS]
  N[Curated notes with source URLs] --> G
  E --> H[Agreement and severity rules]
  F --> H
  G --> H
  H --> I[Hypothesis or review]
  I --> J[Optional Qwen draft on supported complete cases]
  I --> K[(SQL case history)]
  J --> K
  K --> L[Dashboard and analysis]
```

### How the assistant makes a decision

A Random Forest combines log text and numeric features. A separate Isolation Forest trained on healthy samples flags unusual resource use. The classifier and the top documentation match must agree before the assistant recommends a check. A missing metric switches the request to a text-only review path and disables anomaly scoring and draft generation.

FastAPI stores each snapshot in the `cases` table with a generated ID, UTC ingestion time, evidence JSON and result JSON. Native mode uses SQLite. Docker Compose uses PostgreSQL. Repeated snapshots can belong to the same incident.

## Decision rules

| Evidence | Response |
|---|---|
| Any percentage missing | Run text-only review. Leave the combined prediction, vote, anomaly and draft empty |
| Complete, normal vote at least 0.55 and no anomaly | Return `no alert` with informational priority |
| Complete, supported fault and either four or more restarts or at least one resource at 95% or higher | Return a high-priority hypothesis |
| Other supported complete fault | Return a medium-priority hypothesis |
| Conflicting or weak evidence | Request review and withhold advice |

The [retrieval rules](RAG_PIPELINE.md) decide whether a fault has sufficient support. A raw classifier prediction can still appear in the stored record after the application withholds a recommendation.

## Persistence

The `cases` table has an integer primary key (`id`), a UTC ingestion timestamp (`created_utc`), and two JSON columns (`evidence` and `result`). The API inserts a new row for every submission. The [SQL example](../evaluation/analysis.sql) groups observations by hour, resource and category. Repeated submissions can describe one incident.

## Local incident correlation

The [monitor](../triage/live.py) removes duplicate OS record IDs before the [incident book](../triage/incidents.py) groups failures by application name and failure type. Different processes with the same name can share a group. Resource alerts have separate groups for CPU, memory and disk. The grouping design draws on [Alertmanager](https://prometheus.io/docs/alerting/latest/alertmanager/). No additional service is required.

[pandas.merge_asof](https://pandas.pydata.org/docs/reference/api/pandas.merge_asof.html) matches each failure to the latest host sample at or before its timestamp, within 30 seconds. A missing match stays unknown. Host readings cannot establish which process caused a failure. The session queue is separate from the SQL history of manual checks.

## Repository map

| File | Purpose |
|---|---|
| triage/data.py | Seeded simulation, message partitions and numeric features |
| collect.py | One-shot host or Kubernetes collection with review |
| triage/engine.py, triage/notes.tsv | ML, retrieval, original pipe-delimited notes, citation validation |
| api.py, dashboard.py | HTTP routes, SQL storage and Streamlit review |
| evaluation/eda.py, evaluation/analysis.sql | Descriptive analysis and PostgreSQL aggregation |
| evaluation/evaluate.py, results/results_release.json | Repeatable benchmark and recorded metrics |
| tests/test_system.py, tests/test_dashboard.py | Collector-to-API integration, storage, split, fallback and UI tests |
| tests/test_engine.py, tests/test_collect.py | Credential masking, draft validation and offline collector tests |
| Dockerfile, compose.yaml | Tested PostgreSQL deployment with API and UI health checks |
| evaluation/verify_answers.py, evaluation/check_fallback.py, evaluation/pilot.py | HTTP generation tests, partial evidence replay and local human pilot |
| infrastructure/, kubernetes/ | Lab setup, fault scenarios, evidence capture and recovery checks |
