# Infra Triage

[![Tests](https://github.com/AdityaSansole/infra-triage/actions/workflows/ci.yml/badge.svg)](https://github.com/AdityaSansole/infra-triage/actions/workflows/ci.yml)

**Linux and Kubernetes troubleshooting with machine learning and retrieval-augmented generation**

[Aditya Sansole](https://github.com/AdityaSansole) · [Quick demo](DEMO.md) · [Evaluation](EVALUATION.md) · [Kubernetes lab](infrastructure/lab-runbook.md)

Infra Triage turns logs, Kubernetes events and resource metrics into a suggested diagnosis, a documented next check and a case history filterable by source. It runs locally and leaves remediation to the engineer.

For example, an `OOMKilled` event tells you how a container stopped. To investigate why, the assistant points you to the previous memory peak, the configured limit and node pressure. When measurements are missing, it can suggest a relevant reference while keeping the case in review.

## Dashboard

The dashboard connects each observation to the supporting note and a next check. These screenshots use an isolated database with 18 synthetic snapshots.

![Memory hypothesis with resource history, severity and a documented next step](docs/screenshots/memory.png)

<details>
<summary>See how the assistant handles an image pull failure with no resource samples</summary>

The application suggests a documentation check and keeps this case in review. Missing percentages stay unknown.

![Image pull incident with unavailable metrics and a review-only text match](docs/screenshots/review.png)

</details>

## What the lab uncovered

A disposable kind cluster reproduced a crash loop, an image pull failure, an OOM kill, high CPU use, a Service connectivity failure, disk exhaustion and a permission denial. A healthy control and seven recovery checks completed the experiment. The Linux collectors also ran on the Debian systemd node.

Only **2 of 8** reviewed trials had all required metrics. The other six illustrate a real support problem. A container that cannot start may have no CPU sample. A separate text classifier and a documentation match now suggest a check without filling in missing values. In offline TF-IDF replay, the assistant suggested the correct family for five of those cases and withheld a suggestion for the sixth. All six stayed in review.

[Lab evidence](docs/lab-results.md) · [Reproduction steps](infrastructure/lab-runbook.md) · [Aggregate results](lab_results.json)

## Run locally

```bash
git clone https://github.com/AdityaSansole/infra-triage.git
cd infra-triage
```

Use Python 3.12 or 3.13. Start in this directory. Windows PowerShell commands follow. For Linux use `python3 -m venv .venv` and `source .venv/bin/activate`, then substitute `python` for the Windows interpreter path.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\python -m uvicorn api:app --host 127.0.0.1 --port 8000
```

Open another terminal in this directory.

```powershell
.\.venv\Scripts\python -m streamlit run dashboard.py --server.address 127.0.0.1
```

Open [dashboard](http://127.0.0.1:8501) or [API docs](http://127.0.0.1:8000/docs). Click **Analyze** with the default memory example. Read the evidence, check the source and compare the classifier vote with the anomaly flag. Click **Add 16 demo snapshots** once. Filter synthetic data, inspect a second case, then try an unfamiliar message. The review queue is a useful outcome. Each submission creates a row.

If using the existing interpreter with dependencies installed, simply use `python` for both launch commands. No external service is required for the keyword baseline. First use trains the small forests in memory.

### Enable semantic search

Stop the API and set these variables in its terminal before restarting. The first download requires internet if the model is missing. Clear DOWNLOAD after caching. DENSE=0 selects TF-IDF. On low-memory machines run evaluation and the UI separately.

```powershell
$env:DENSE="1"
$env:DOWNLOAD="1"
$env:OMP_NUM_THREADS="2"
.\.venv\Scripts\python evaluate.py
.\.venv\Scripts\python -m uvicorn api:app
```

`evaluate.py` writes results_current.json and preserves the release snapshot. Set DENSE=1 to include both retrieval methods. The optional local generator uses Ollama on loopback. With Ollama running, run `ollama pull qwen2.5:1.5b` if absent and select **Draft with local Ollama**. Check every generated statement against the linked material. A failed or malformed response leaves the note available.

## Collect a snapshot

Use `python collect.py --details` on a systemd lab host. For a disposable Kubernetes context, try the following after deploying the [lab scenarios](kubernetes/scenarios.md).

```powershell
python collect.py --context kind-lab --namespace infra-triage-lab --pod triage-high-cpu --container app --auto-metrics
```

CPU and memory use the chosen container's usage divided by its configured limit. A missing limit, unavailable sample or value outside 0–100 produces an unknown measurement. Supply `--disk` only with a measured percentage. Add `--submit` to review the payload before storing it on the local API. The dashboard lists missing fields and may show a text-only suggestion for review. A real zero remains zero.

Run `python lab.py cpu` to preview a bounded standalone JSON example without contacting Kubernetes. Run `python infrastructure/run_lab_scenarios.py validate` for the separate YAML suite with a healthy control. Use one lab variant at a time.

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

## Measured results

Windows CPU run with Python 3.13.15, scikit-learn 1.9.0, sentence-transformers 6.1.0 and FAISS 1.15.1. See [release benchmark](results_release.json). The following table uses synthetic labels and authored queries.

| Measure | Observed | Interpretation |
|---|---:|---|
| Random Forest macro-F1 | 0.932 | 480 train rows, 160 test rows, 16 distinct held-out messages |
| Most frequent baseline macro-F1 | 0.028 | Weak baseline on eight balanced classes |
| High CPU recall | 10/20 | Investigate missed phrasing and overlap with healthy load |
| Isolation Forest recall | 51/140 | Resource-only alerts miss many fault types |
| False alarm rate | 2/20 | Very small healthy sample |
| TF-IDF vs MiniLM top-1 hits | 11 vs 13 of 14 | Category match across 14 notes |
| MiniLM top-3 hits | 14/14 | Tiny corpus |
| Cases with a hypothesis | 110/160 | 110 matched the simulated class. This does not verify root cause |
| Warm p50 / p95 | 135 / 373 ms | In-process dense triage excluding initialization, HTTP, SQL and generation |

The generator encodes strong correlations. Repeated templates make these results optimistic. In a separate [HTTP evaluation](answers_release.json), local Qwen produced seven drafts with matching citation IDs. Six met the full review rubric. See [limitations and latency](EVALUATION.md). The project has no production accuracy or time-savings estimate.

## Continuous integration

The [GitHub Actions workflow](.github/workflows/ci.yml) checks the lab manifests, validates Docker Compose and runs the offline tests on Ubuntu with Python 3.12. It runs on pushes to main, pull requests and manual dispatch. The workflow skips the optional embedding dependencies and requires neither cluster credentials nor model downloads. [Separate benchmarks](EVALUATION.md) cover MiniLM, FAISS, local generation and live infrastructure.

## Repository map

| File | Purpose |
|---|---|
| data.py | Seeded simulation, message partitions and numeric features |
| collect.py | One-shot host or Kubernetes collection with review |
| engine.py, notes.tsv | ML, retrieval, original pipe-delimited notes, citation validation |
| api.py, dashboard.py | HTTP routes, SQL storage and Streamlit review |
| eda.py, analysis.sql | Descriptive analysis and PostgreSQL aggregation |
| evaluate.py, results_release.json | Repeatable benchmark and recorded metrics |
| test_system.py, test_dashboard.py | Collector-to-API integration, storage, split, fallback and UI tests |
| test_engine.py, test_collect.py | Credential masking, draft validation and offline collector tests |
| Dockerfile, compose.yaml | Tested PostgreSQL deployment with API and UI health checks |
| verify_answers.py, check_fallback.py, pilot.py | HTTP generation tests, partial evidence replay and local human pilot |
| infrastructure/, kubernetes/ | Lab setup, fault scenarios, evidence capture and recovery checks |

## Boundaries and attribution

Local single-user use only. The service lacks authentication. Regex masking is incomplete. Use synthetic data or reviewed lab logs only. Keep raw logs, credentials, cluster configs and local databases out of Git. Never execute generated text. App timestamps record ingestion. Snapshot counts can include repeats.

Aditya Sansole developed this project with implementation and testing assistance from Codex and Antigravity. Design references include [OpenShift Lightspeed](https://github.com/openshift/lightspeed-service) for documentation grounding, [K8sGPT](https://github.com/k8sgpt-ai/k8sgpt) for resource analysis and [HolmesGPT](https://github.com/HolmesGPT/holmesgpt) for evidence-driven investigation. [Loghub](https://github.com/logpai/loghub) is a candidate external dataset. No repository code or dataset was copied. The fourteen notes are original summaries and suggested checks. [Each links to its public reference](notes.tsv). Review upstream licenses before redistributing documentation, models or logs.
