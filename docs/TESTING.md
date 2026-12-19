[Infra Triage](../README.md)

# Testing and validation

Run commands from the repository root. The offline suite uses synthetic fixtures, mocked cluster commands, isolated SQLite storage and Streamlit app tests. A successful offline run does not verify a live cluster or local LLM.

## Reproduce the measurements

Use a native environment with the dependencies installed.

```powershell
python -m pytest -q
python infrastructure/run_lab_scenarios.py validate
python -m evaluation.eda
python -m evaluation.compare_models
python -m evaluation.evaluate
```

Set `DENSE=1` with the model cached to include FAISS. The [evaluation notes](EVALUATION.md) separate the original results from the current corpus. With Ollama running locally and Qwen downloaded, `python -m evaluation.verify_answers` sends synthetic prompts to an isolated HTTP server backed by temporary SQLite. Read `results/answers_current.json` before interpreting the counts. The [lab runbook](#collect-and-verify-kubernetes-lab-observations) describes how to collect a new local dataset for `python -m evaluation.evaluate_lab` and `python -m evaluation.check_fallback`. Private observations are excluded from the release.

`evaluation/compare_models.py` rewrites `results/comparison.json`. Use a clean checkout for comparisons. The [dashboard walkthrough](DEPLOYMENT.md#two-minute-walkthrough) also covers persistence across service restarts.

## Continuous integration

The [GitHub Actions workflow](../.github/workflows/ci.yml) checks the lab manifests, validates Docker Compose and runs the offline tests on Ubuntu with Python 3.12. It runs on pushes to main, pull requests and manual dispatch. The workflow skips the optional embedding dependencies and requires neither cluster credentials nor model downloads. [Separate benchmarks](EVALUATION.md) cover MiniLM, FAISS, local generation and live infrastructure.

## Collect and verify Kubernetes lab observations

Run these PowerShell commands from the project root. Use the private kubeconfig of a disposable local kind cluster. Never point this exercise at a shared cluster. Confirm the server is the loopback endpoint of the intended node before applying anything. The context name alone is insufficient.

### 1. Check the environment

The original cluster was removed after the experiment. To recreate it, start Docker Desktop and use the [kind quick start](https://kind.sigs.k8s.io/docs/user/quick-start/) to obtain kind. Choose an unused name and kubeconfig path. For example, from the project root with kind on PATH, run the following only for a new lab.

```powershell
New-Item -ItemType Directory -Force private/phase3b | Out-Null
$env:KUBECONFIG = Join-Path (Get-Location) 'private/phase3b/config'
kind create cluster --name triage3b --kubeconfig $env:KUBECONFIG --wait 150s
```

Install [Metrics Server](https://github.com/kubernetes-sigs/metrics-server/releases/tag/v0.9.1) on the verified lab context before preflight. For this single-node run, the kubelet certificate named the node hostname. We mounted the node's public kubelet certificate in the metrics-server deployment through a ConfigMap, set `--kubelet-certificate-authority=/lab/kubelet.crt` and `--kubelet-preferred-address-types=Hostname`, and mapped the hostname to its current internal address with a pod hostAlias. Regenerate this mapping and certificate for a new lab. Do not reuse private cluster credentials or stale server addresses.

```powershell
$env:KUBECONFIG = Join-Path (Get-Location) 'private/phase3b/config'
$ctx = 'kind-triage3b'
$ns = 'infra-triage-lab'
kubectl --context $ctx config view --minify -o jsonpath='{.clusters[0].cluster.server}'
python infrastructure/preflight.py --context $ctx --timeout 30
python infrastructure/run_lab_scenarios.py validate
python infrastructure/run_lab_scenarios.py list
```

Require Ready nodes, a working Metrics Server and actual pod samples. Use one experiment at a time. The named namespace must be dedicated to this lab. Cleanup removes all lab-labeled pods and services in it.

Check that the preflight JSON reports `ready_for_lab: true`. Discovery of the pod metrics endpoint does not guarantee that a fresh sample is available. A node-only reading cannot validate the container collector.

### 2. Healthy baseline

Before accepting the control, confirm that the `kubectl top` command below returns both CPU and memory for the target container. If the sample is missing, wait for the next collection interval and retry. Keep unavailable measurements null and record the gap separately.

```powershell
python infrastructure/run_lab_scenarios.py apply --context $ctx --scenario 00-healthy-control
kubectl --context $ctx -n $ns wait --for=condition=Ready pod/triage-healthy-control --timeout=90s
kubectl --context $ctx -n $ns logs triage-healthy-control -c app
kubectl --context $ctx -n $ns top pod triage-healthy-control --containers
python infrastructure/capture_trial.py --context $ctx --scenario 00-healthy-control
```

Allow one or two scrape intervals for metrics. Look for a Ready app container, zero restarts and the health check log. Keep the printed run ID. View its private JSON before accepting it. For a measured disk percentage use the appropriate mount and pass its percentage via --disk. Never fill missing fields with example numbers.

### 3. Repeated startup failure

```powershell
python infrastructure/run_lab_scenarios.py cleanup --context $ctx
python infrastructure/run_lab_scenarios.py apply --context $ctx --scenario 01-crashloopbackoff
kubectl --context $ctx -n $ns get pod triage-crashloop
kubectl --context $ctx -n $ns logs triage-crashloop -c app
kubectl --context $ctx -n $ns logs triage-crashloop -c app --previous
kubectl --context $ctx -n $ns get events --field-selector involvedObject.name=triage-crashloop
python infrastructure/capture_trial.py --context $ctx --scenario 01-crashloopbackoff
```

Wait until a restart has occurred. Confirm the waiting reason CrashLoopBackOff, previous exit code 1 and missing configuration message. This injected process deliberately exits. It does not prove a real config file is absent.

### 4. Recovery and review

Run cleanup, then repeat step 2 with a fresh pod. Confirm the later control is healthy. This verifies recovery by replacing the failing workload with the control. It does not prove that an in-place repair works. Review the saved observations before accepting them. Replace all placeholders.

```powershell
python infrastructure/review_trial.py BASELINE_ID accept --reason "Ready, zero restarts and success log"
python infrastructure/review_trial.py FAULT_ID accept --recovery LATER_CONTROL_ID --reason "Restart delay, exit 1 and expected startup error"
python infrastructure/review_trial.py INVALID_ID reject --reason "Unexpected image fetch failure"
python -m evaluation.compare_models --lab private/reviewed.jsonl
```

Exit 2 from capture means evidence did not match. Inspect cause before retrying. Reject unrelated failures, contaminated samples, missing discriminating evidence and repeated observations of an already accepted pod. Keep rejected runs out of model evaluation. Use one reviewer at a time. Keep private/ out of version control.

### 5. Remaining trials

Repeat the cleanup, apply, capture and recovery sequence per row. Substitute the scenario key in both apply and capture. Existing resource caps and deadlines stay in place.

| Key | Pod / container | Verify |
|---|---|---|
| 02-imagepullbackoff | triage-imagepull / app | Waiting reason and event identifying the nonexistent tag. Check for unrelated registry failures |
| 03-oomkilled | triage-oomkilled / app | OOMKilled termination reason. Exit 137 alone is inconclusive |
| 04-high-cpu | triage-high-cpu / app | At least 80m against 100m limit during the bounded loop. Capture before deadline |
| 05-service-connectivity | triage-net-client / probe | Ready backend, selector mismatch, empty EndpointSlices and failed probe |
| 06-disk-exhaustion | triage-disk-full / writer | ENOSPC on the 8Mi memory-backed scratch mount. Do not fill the host disk |
| 07-permission-error | triage-permission-denied / reader | Completed setup and permission denied reading the zero-mode test fixture |

For Linux use a disposable systemd host. Run `python collect.py --details` and compare with `df -h /`, `systemctl --failed --type=service` and recent journal warnings. Review locally. Avoid mixing host-wide metrics with container-limit percentages.

### Blank review record

```text
Run ID / observed UTC / environment:
Scenario / intentional change:
Observed state / termination reason / current and previous log evidence:
CPU and memory usage / limits / disk mount / unavailable fields:
Alternative explanation checked:
Recovery control ID / time / result:
Decision / verified label or rejection reason:
```

At the end run `python infrastructure/run_lab_scenarios.py cleanup --context $ctx`. The private kubeconfig is a credential. Keep it local. Destroy only the dedicated kind cluster when the lab session ends.

## Copilot verification

Run these from the repository root after installing the Python dependencies.

```powershell
python -m pytest -q
node tests/test-extension.js
python -m evaluation.replay_monitor
python -m evaluation.copilot_load
python -m evaluation.live_forecast --samples 181
```

The replay advances a simulated clock by five seconds per reading. It exercises alert grouping, recovery, failure correlation and eviction. The load check uses synthetic data and four concurrent in-process ASGI clients. It fails on an HTTP error or stale sample. Neither check starts a live listener.

The final command samples the local computer for about 15 minutes and prints aggregate scores. To evaluate an existing private JSONL capture, use `python -m evaluation.live_forecast --input private/readings.jsonl`. Each record needs an ISO timestamp in `time` and numeric `cpu`, `memory` and `disk` percentages. Keep recordings out of Git.

For an editor smoke test start the service and expand Explorer > Infra Triage. Confirm readings refresh, ask about CPU, and open an existing incident to check the timeline. Stop the service and check the disconnected message.

## Storage and recovery checks

Run python -m evaluation.operations_lab only with permission to create disposable local Docker containers. It uses a temporary PostgreSQL instance, tests incident updates and session separation, and verifies cancellation against a failed network-disabled BusyBox container. It removes only the containers created by that invocation. A separate approved trial verified a single start and the expected exit code 2. A temporary limited Windows sign-in task successfully ran the monitor help command and was removed. These checks do not establish reboot recovery or external server connectivity.
