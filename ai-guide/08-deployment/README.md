# 08 · Deployment

[Project map](../README.md) · [Setup](../../README.md) · [Container image](../../Dockerfile) · [Compose services](../../compose.yaml) · [Kubernetes lab scenarios](../../kubernetes/README.md)

**Goal** — Run a private local lab with reproducible services and bounded disposable Kubernetes fault scenarios.

Start from the project root with dependencies installed. Run each command in a separate terminal.

```powershell
python -m uvicorn api:app --host 127.0.0.1 --port 8000
python -m streamlit run dashboard.py --server.address 127.0.0.1
```

Open [API docs](http://127.0.0.1:8000/docs) and [dashboard](http://127.0.0.1:8501). Native mode supports local Ollama. Compose uses PostgreSQL and defaults to lexical retrieval. Container loopback cannot reach host Ollama.

For Compose set a private alphanumeric `DB_PASSWORD` in the shell. Run `docker compose config --quiet` to validate configuration, then `docker compose build api` and `docker compose up -d --wait --wait-timeout 240` as in the [demo](../../DEMO.md) with Docker running. Stop with `docker compose down`. The named volume retains history.

## Disposable local Kubernetes lab (~8 GB RAM safe)

All reproducible fault scenarios (`CrashLoopBackOff`, `ImagePullBackOff`, `OOMKilled`, `High CPU`, `Service connectivity`, `Disk exhaustion`, `Permission error`, plus a healthy control) live under `kubernetes/` and are capped by `kubernetes/namespace-quota.yaml` (`512Mi` total memory, `1000m` total CPU, `256Mi` ephemeral storage) in namespace `infra-triage-lab`.

```powershell
# Validate manifests offline (no cluster required)
python infrastructure/run_lab_scenarios.py validate

# List scenario pods and collector commands
python infrastructure/run_lab_scenarios.py list

# Apply one scenario at a time to a verified local lab context (e.g., kind-lab)
python infrastructure/run_lab_scenarios.py apply --context kind-lab --scenario 03-oomkilled
python infrastructure/run_lab_scenarios.py collect --context kind-lab --scenario 03-oomkilled

# Remove only labeled lab pods and services after capturing observations
python infrastructure/run_lab_scenarios.py cleanup --context kind-lab
```

`infrastructure/run_lab_scenarios.py` rejects production or managed-cloud context names (`prod`, `eks`, `gke`, `aks`, `openshift`, etc.).

**Check changes** — Verify API and UI access, submit a synthetic case, restart services and check persistence. Keep all lab services bound to loopback and never apply lab scenarios to shared or production clusters.
