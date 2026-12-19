# Infra Triage

[![Tests](https://github.com/AdityaSansole/infra-triage/actions/workflows/ci.yml/badge.svg)](https://github.com/AdityaSansole/infra-triage/actions/workflows/ci.yml)

**Linux and Kubernetes troubleshooting with machine learning and retrieval-augmented generation**

[Aditya Sansole](https://github.com/AdityaSansole) · [Requirements](requirement.md) · [Quick demo](docs/DEPLOYMENT.md#two-minute-walkthrough) · [Test results](docs/EVALUATION.md)

Infra Triage turns logs, Kubernetes events and resource metrics into a suggested diagnosis, a documented next check and a case history you can filter by source. It runs locally and leaves remediation to the engineer.

For example, an `OOMKilled` event tells you how a container stopped. To investigate why, the assistant points you to the previous memory peak, the configured limit and node pressure. When measurements are missing, it can suggest a relevant reference while keeping the case in review.

## Dashboard

The dashboard connects each observation to the supporting note and a next check. These screenshots use an isolated database with 18 synthetic snapshots.

![Memory hypothesis with resource history, severity and a documented next step](docs/screenshots/memory.png)

<details>
<summary>See how the assistant handles an image pull failure with no resource samples</summary>

The application suggests a documentation check and keeps this case in review. Missing percentages stay unknown.

![Image pull incident with unavailable metrics and a review-only text match](docs/screenshots/review.png)

</details>

## Project structure

| Location | Contents |
|---|---|
| `api.py`, `dashboard.py`, `collect.py` | Start the API, open the dashboard or collect a snapshot |
| [triage/](triage/) | Classification, anomaly detection, masking and retrieval notes |
| [collectors/](collectors/) | Linux and Kubernetes data collection and unit conversion |
| [evaluation/](evaluation/) | Benchmark scripts, exploratory analysis, SQL and human pilot |
| [results/](results/) | Saved benchmark reports and example diagnoses |
| [tests/](tests/) | Automated checks and sanitized fixtures |
| [infrastructure/](infrastructure/) and [kubernetes/](kubernetes/) | Local lab tools and bounded fault scenarios |
| [docs/](docs/) | Technical guides and screenshots |

## Documentation

| Guide | What you can learn |
|---|---|
| [Technical requirements](requirement.md) | Choose hardware, software and optional services for your setup |
| [Architecture](docs/ARCHITECTURE.md) | Follow a snapshot through the models, decision rules and database |
| [API](docs/API.md) | Submit evidence and retrieve stored cases |
| [Data pipeline](docs/DATA_PIPELINE.md) | Collect and prepare Linux and Kubernetes observations |
| [RAG pipeline](docs/RAG_PIPELINE.md) | Compare TF-IDF with MiniLM and FAISS and enable local Qwen |
| [Evaluation](docs/EVALUATION.md) | Inspect model scores, live trials, latency and limitations |
| [Testing](docs/TESTING.md) | Run offline checks and reproduce the fault experiments |
| [Deployment](docs/DEPLOYMENT.md) | Start Docker Compose or set up a disposable Kubernetes lab |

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

## What the lab uncovered

Only two of eight Kubernetes trials had all required metrics. For the remaining six, the text-only fallback suggested the correct fault family five times and withheld one suggestion. All six stayed in review. [See the observations and limitations](docs/EVALUATION.md#linux-and-kubernetes-lab-results).

## Boundaries and attribution

Local single-user use only. The service lacks authentication. Regex masking is incomplete. Use synthetic data or reviewed lab logs only. Keep raw logs, credentials, cluster configs and local databases out of Git. Never execute generated text. App timestamps record ingestion. Snapshot counts can include repeats.

Aditya Sansole developed this project with implementation and testing assistance from Codex and Antigravity. Design references include [OpenShift Lightspeed](https://github.com/openshift/lightspeed-service) for documentation grounding, [K8sGPT](https://github.com/k8sgpt-ai/k8sgpt) for resource analysis and [HolmesGPT](https://github.com/HolmesGPT/holmesgpt) for evidence-driven investigation. [Loghub](https://github.com/logpai/loghub) is a candidate external dataset. No repository code or dataset was copied. The fourteen notes are original summaries and suggested checks. [Each links to its public reference](triage/notes.tsv). Review upstream licenses before redistributing documentation, models or logs.
