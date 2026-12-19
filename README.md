# Infra Triage

[![Tests](https://github.com/AdityaSansole/infra-triage/actions/workflows/ci.yml/badge.svg)](https://github.com/AdityaSansole/infra-triage/actions/workflows/ci.yml)

**Linux and Kubernetes troubleshooting with machine learning and retrieval-augmented generation**

[Aditya Sansole](https://github.com/AdityaSansole) · [Requirements](requirement.md) · [Quick demo](docs/DEPLOYMENT.md#two-minute-walkthrough) · [Test results](docs/EVALUATION.md)

Infra Triage is an independent project by Aditya Sansole. It turns logs, Kubernetes events and resource metrics into a suggested diagnosis, a documented next check and a case history you can filter by source. It runs locally and leaves remediation to the engineer.

For example, an `OOMKilled` event tells you how a container stopped. To investigate why, the assistant points you to the previous memory peak, the configured limit and node pressure. When measurements are missing, it can suggest a relevant reference while keeping the case in review.

## Dashboard

Use the **Assistant** switch to open the [right-hand troubleshooting chat](docs/RAG_PIPELINE.md#dashboard-assistant). Try **What does OOMKilled mean?** or include the selected error and ask what to check first. Turn off **Local AI** for direct reference lookup.

The dashboard connects each observation to the supporting note and a next check. These screenshots use an isolated database with synthetic examples.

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

Open the [dashboard](http://127.0.0.1:8501) or [API docs](http://127.0.0.1:8000/docs). Keep both terminals running.

1. **Try an example** and click **Check this example**. Read the possible explanation and first troubleshooting step.
2. **Check my own log** accepts a sanitized error and restart count. Leave unknown percentages blank.
3. **Past checks** lets you reopen saved results, filter by source and expand trends. Each submission saves one check.

If using the existing interpreter with dependencies installed, simply use `python` for both launch commands. No external service is required for the keyword baseline. First use trains the small forests in memory.

## Monitor this computer

Open **Live monitor** on the [native dashboard](http://127.0.0.1:8501) and select **Start monitoring**. Use the loopback launch command above on a trusted personal computer. This view samples the machine running Streamlit. It does not require a running API, Ollama or uploaded files.

- Check current CPU, memory and system drive use every five seconds. CPU rankings need two samples. Process names are grouped, and inaccessible processes are skipped.
- Watch for 30 seconds of sustained pressure at 90% CPU or memory or 95% disk usage. A recovery event appears once usage falls more than three percentage points below the threshold.
- See recent Windows application crash and hang reports or Linux systemd failure and core dump summaries. The monitor polls every 15 seconds for up to 40 records from the previous two minutes. Coverage depends on system logging and permissions.
- Ask "Which app uses the most memory?", "Any crashes?" or "What happened recently?" Answers use local keyword matching and measured data. A busy app alone does not establish a cause.

The dashboard process shares up to 180 samples and 100 events across local tabs. Closing a tab leaves monitoring running. Select **Stop and clear monitoring history** or stop the Streamlit process to end collection. History is held in memory and separate from saved manual checks. Direct remote sessions and the Compose profile disable this view. Do not expose the local dashboard through a proxy.

### Investigate a live incident

Open **Live monitor** and start monitoring. The **Incidents** panel appears after the first sample. Repeated reports for the same application name and failure type share one incident. Select **Start investigation** to track a problem. After verifying that the app works again, select **Confirm recovery**. A new report reopens it. Select **Include resolved incidents** to see past recoveries.

Resource incidents close when usage falls more than three percentage points below the alert threshold. The timeline shows the six latest entries. The monitor retains up to 100 incident groups and 20 entries per group in memory. Stopping monitoring clears the session. This feature never restarts processes or changes settings.

## What the lab uncovered

Only two of eight Kubernetes trials had all required metrics. For the remaining six, the text-only fallback suggested the correct fault family five times and withheld one suggestion. All six stayed in review. [See the observations and limitations](docs/EVALUATION.md#linux-and-kubernetes-lab-results).

## Boundaries and attribution

Local single-user use only. Configure [access controls](docs/API.md#access-and-history) before use. Regex masking is incomplete. Use synthetic data or reviewed lab logs only. Keep raw logs, credentials, cluster configs and local databases out of Git. Never execute generated text. App timestamps record ingestion. Snapshot counts can include repeats.

Codex and Antigravity assisted with implementation and testing. Design references include [K8sGPT](https://github.com/k8sgpt-ai/k8sgpt) for resource analysis and [HolmesGPT](https://github.com/HolmesGPT/holmesgpt) for evidence-driven investigation. [Loghub](https://github.com/logpai/loghub) is a candidate external dataset. No repository code or dataset was copied. The fourteen notes are original summaries and suggested checks. [Each links to its public reference](triage/notes.tsv). Review upstream licenses before redistributing documentation, models or logs.

## Live infrastructure copilot

Run these commands from the repository in a native Python environment.

```powershell
python -m pip install -r requirements-copilot.txt
python -m copilot
```

In another terminal run `python -m streamlit run dashboard.py --server.address 127.0.0.1`. Select **Copilot**. Ask "Which app uses the most memory?" or choose an incident to review its timeline. Optional local Ollama explanations use the last five timeline entries. Verify hypotheses before acting.

For optional workload log alerts run `python -m copilot --docker --logs`. Only enable this on trusted workloads. See the deployment guide for Kubernetes access and sampling limits.

The background service keeps monitoring while the page is closed. Stop it with Ctrl+C to discard its in-memory session. The separate Live monitor page has its own history. See [desktop, VS Code, Docker, Kubernetes and MCP setup](docs/DEPLOYMENT.md#copilot-clients).

## Connected monitoring

Open Copilot and turn on **Use live readings** in the assistant. Ask "Why is my computer slow right now?" to retrieve host guidance alongside the latest measurements. Start the monitor with `python -m copilot --notify` for desktop alerts. See [background startup, remote Linux and recovery](docs/DEPLOYMENT.md#connected-monitoring) for optional setup.

## Install on Windows

With Python 3.11 or newer on PATH, stop existing local instances and double-click Install.cmd in the checkout. This creates a virtual environment, installs dependencies, creates a local API credential and registers three sign-in tasks. It opens the dashboard when ready. See [setup and removal](docs/DEPLOYMENT.md#windows-installation-and-storage) for PostgreSQL, password protection and the standalone commands.
