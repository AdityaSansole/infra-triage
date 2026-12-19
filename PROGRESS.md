# Infra Triage · Portfolio progress

**20 of 20 portfolio milestones complete.** Updated 19 December 2026. This checklist covers the local prototype. The human exercise tested feasibility only. Production performance and productivity impact remain open questions.

[Run the demo](DEMO.md) · [Release evidence](EVALUATION.md) · [Live lab findings](ANTIGRAVITY_PHASE3B_REPORT.md)

## Completed

- [x] 01 · Generate seven synthetic fault families and healthy controls.
- [x] 02 · Validate snapshots and mask common credential fields.
- [x] 03 · Implement Linux and Kubernetes collection with offline fixtures.
- [x] 04 · Preserve incomplete evidence and defer model scoring.
- [x] 05 · Implement Pandas exploratory analysis and SQL queries.
- [x] 06 · Evaluate Random Forest and Isolation Forest on simulated observations.
- [x] 07 · Benchmark TF-IDF against MiniLM and FAISS.
- [x] 08 · Integrate local Qwen with citation checks and smoke-test one draft.
- [x] 09 · Test FastAPI, SQLite history and Streamlit rendering.
- [x] 10 · Validate eight bounded lab scenarios offline.
- [x] 11 · Build and test the [lab readiness checker](infrastructure/preflight.py).
- [x] 12 · Run [six model comparisons](comparison.json) and add a separate lab evaluation path.

- [x] 13 · Verified Docker, a disposable kind node and live pod measurements.
- [x] 14 · Captured a healthy control, crash loop and independent healthy recovery.
- [x] 15 · Reproduced the other six faults and ran the Linux collectors on the Debian systemd node.
- [x] 16 · Compared classifiers on eight lab trials and measured anomaly coverage on the two complete observations. [Aggregate results](lab_results.json).
- [x] 17 · Expanded to 14 source notes, tested six unsupported queries and reviewed seven local Qwen drafts for evidence, citation and latency.
- [x] 18 · Verified Compose readiness, PostgreSQL persistence through restarts, SQL aggregation and the live Streamlit view.
- [x] 19 · Conducted a two-case human feasibility exercise with logs alone and with a source note. Reviewed correctness and approximate reply windows privately. [Limitations and follow-up design](EVALUATION.md#human-pilot).
- [x] 20 · Prepared the sanitized release, reproducible [demo](DEMO.md), reports and [portfolio claims](PORTFOLIO.md).

## Future work

Repeat the [eight-case pilot](pilot.py) with independent reviewers, collect more varied workloads and measure false alerts by host-hour. Optional Ansible remediation and OpenShift deployment are outside this MVP count.

## Phase 3 evidence

Run `python compare_models.py` from the project root. This writes comparison.json without replacing results.json or changing the deployed model. All six candidates trained on 480 synthetic snapshots and used the same 160 test rows from 16 held-out messages.

| Inputs | Random Forest macro-F1 | Logistic regression macro-F1 |
|---|---:|---:|
| Text | 0.8667 | 0.8667 |
| Metrics | 0.5710 | 0.4969 |
| Both | 0.9323 | 0.9937 |

The combined forest missed ten CPU examples, predicting network nine times and disk once. Combined logistic regression misclassified one crash as CPU. Simulated values encode the class and messages repeat. Keep the existing model until independent data confirms the improvement.

## Evaluate reviewed runs

Use `python compare_models.py --lab private/reviewed.jsonl` to score a separate dataset against the synthetic training set. Use one sanitized JSON object per independent run. The following example illustrates the format only.

```json
{"run_id":"example-001","label":"crash","message":"container restarted after exit","cpu":12,"memory":36,"disk":null,"restarts":4}
```

Use labels from [data.py](data.py) only after verifying the observed fault. Store timestamps, environment, fault injection and recovery evidence separately by run ID. Incomplete rows count toward missing coverage and are excluded from all six model scores. This example alone therefore produces no scores. Macro-F1 averages only classes present in the scored subset. Confusion matrices use true labels as rows and predictions as columns in matrix_order. Keep raw evidence private.

[Historical Phase 3 assignment](PHASE3.md) · [Readiness review](ANTIGRAVITY_PHASE3_REPORT.md)
