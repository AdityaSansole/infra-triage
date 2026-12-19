# Technical requirements

For a first run, use **Python 3.12 or 3.13** on Windows or Linux with a browser. The [local demo](README.md#run-locally) uses SQLite, synthetic snapshots and TF-IDF search. It runs on a CPU without a Kubernetes cluster, cloud account, paid API key or local language model.

## Hardware planning

These are estimates for a development machine. The project has no measured hardware minimum.

| Workload | CPU cores | RAM | Free disk space |
|---|---:|---:|---:|
| Python demo and offline tests | 2 | 8 GB | 10 GB |
| Local models, containers and Kubernetes experiments | 4 or more | 16 GB or more | 25 GB or more |

On an 8 GB laptop, run the model benchmark, Docker deployment and Kubernetes lab separately. Disk usage depends on Python packages, model caches, container images and retained observations. A GPU is optional.

## Choose what to install

| Feature | Software and access |
|---|---|
| [Native API and dashboard](README.md#run-locally) | Python, pip, venv, a browser and a writable project directory for SQLite. Use Git to clone the repository or extract a ZIP. |
| [Docker deployment](docs/DEPLOYMENT.md) | Docker Engine or Docker Desktop running Linux containers, Compose v2 with `--wait` support and a private alphanumeric `DB_PASSWORD`. Compose supplies Python 3.12 and PostgreSQL 16. |
| [Semantic search](docs/RAG_PIPELINE.md) | Native Python environment with Sentence Transformers, FAISS CPU and cached `sentence-transformers/all-MiniLM-L6-v2` weights. Use `DENSE=1` and allow the initial download with `DOWNLOAD=1`. |
| [Generated diagnoses](docs/RAG_PIPELINE.md) | Native API and a running Ollama service. Download the default model with `ollama pull qwen2.5:1.5b`. Generation also works with TF-IDF. |
| [Linux collection](docs/DATA_PIPELINE.md) | A Linux host with systemd, journalctl and permission to read the relevant journal entries. Extended service checks use systemctl. |
| [Kubernetes collection](docs/DATA_PIPELINE.md) | kubectl, a configured lab context and read access to pods, logs and events. Automatic CPU and memory percentages require pod metrics and container limits. |
| [Fault experiments](docs/TESTING.md) | A disposable local cluster, such as kind with Docker, and permission to create the lab namespace, quotas and workloads. Use Metrics Server for live pod measurements. |

The supplied Compose image uses TF-IDF and omits the embedding libraries. Use native Python for the optional AI features. Initial installation requires internet access unless packages, images and model weights are already available locally.

## Python dependencies

[requirements.txt](requirements.txt) is the installation manifest and contains the version ranges. The full installation includes optional semantic search packages.

| Purpose | Packages |
|---|---|
| Numerical analysis and models | NumPy, pandas, scikit-learn |
| Embeddings and vector search | sentence-transformers, faiss-cpu |
| API and dashboard | FastAPI, Uvicorn, Streamlit, HTTPX |
| Storage | SQLAlchemy, psycopg with binary dependencies |
| Host metrics and tests | psutil, pytest |

## Verify the environment

Run these commands from the repository root in an activated virtual environment. Use the [setup instructions](README.md#run-locally) to create one.

```sh
python --version
python -m pip install -r requirements.txt
python -m pip check
python infrastructure/run_lab_scenarios.py validate
python -m pytest -q
```

The manifest validator and offline tests run without a live cluster. If they pass, follow the [startup and demo instructions](docs/DEPLOYMENT.md).

## Local ports and data

| Address | Service |
|---|---|
| `127.0.0.1:8000` | FastAPI, including interactive documentation at `/docs` |
| `127.0.0.1:8501` | Streamlit dashboard |
| `127.0.0.1:11434` | Optional Ollama service |

Choose one startup method at a time because native and Compose deployments use the same host ports. Compose keeps PostgreSQL on its internal network. Keep the unauthenticated API on loopback and exclude credentials, raw logs and local databases from commits.

## Optional copilot

Install requirements-copilot.txt in the same interpreter as the dashboard. It adds SciPy, the Docker and Kubernetes Python SDKs and the MCP SDK. The floating widget requires Tk and a graphical session. Building the extension requires Node.js and npm. Running it requires VS Code 1.90 or newer. Optional explanations use local Ollama with qwen2.5:1.5b by default.
