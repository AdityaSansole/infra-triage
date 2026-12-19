# Antigravity Phase 2 Report

## Current Status

ACCEPTED FOR OFFLINE USE — Codex reviewed the handoff on 2026-12-18. Live validation remains pending.

## Final Codex verification

After the 59-test handoff, Codex added three lab runner tests and a precision regression check. All 62 tests passed in 12.15 seconds with exit code 0. Two dashboard dependency warnings and a Windows temporary directory cleanup error occurred. Offline validation passed for eight manifests and the quota file.

Apply now checks the manifests, requires a bounded pod deadline and refuses to adopt an unrelated namespace. Cleanup targets only labeled pods and services. The extended collector detects small over-limit readings before rounding.

## Architecture Decisions

1. **Strict Container-Limit Denominators & Zero Fabrication**:
   - In alignment with `ANTIGRAVITY.md` and `api.py` (`Snapshot` nullable `cpu`, `memory`, `disk`), Kubernetes percentage calculations use **only** the selected container's `spec.containers[].resources.limits` as the denominator:
     - `CPU % = round((usage_cores / container_limit_cores) * 100, 2)`
     - `Memory % = round((usage_bytes / container_limit_bytes) * 100, 2)`
   - Node allocatable capacity and `resources.requests` are never substituted, and node queries (`get node`, `nodes/*/proxy/stats/summary`) are avoided.
   - Missing metrics, unparseable `<unknown>` values, and over-limit bursts (`> 100%`) remain `None` in the API snapshot rather than being clipped or fabricated, with explanatory notes stored in `details.metric_notes`.
2. **Modular Collector Package (`collectors/`) + Backward-Compatible CLI (`collect.py`)**:
   - `collectors/units.py` provides `Decimal`-based Kubernetes CPU (`n`, `u`, `m`, cores) and memory (`Ki`/`KiB`..`Ei`/`EiB`, `k`/`kB`..`E`/`EB`) parsers, `kubectl top pod --containers` parsing, container limit lookup, and `systemctl list-units --state=failed` parsing used by `collect.py`.
   - `collectors/common.py`, `collectors/kubernetes_collector.py`, and `collectors/linux_collector.py` provide modular structured collectors supporting Metrics API (`metrics.k8s.io/v1beta1`) with `kubectl top` fallback, extended Linux telemetry (`free_bytes`/`free_gib`, inodes, mounts, `cpu_times_percent`, `load_average`, `swap`, `systemctl --output=json` + `systemctl show`), and strict schema separation between `api.Snapshot` and extended diagnostics.
   - `collect.py` keeps `collect(a)` backward-compatible for manual mode, `--auto-metrics`, `--details`, and existing monkeypatch points (`collect.run`, `collect.psutil`).
3. **Disposable Lab Isolation for ~8 GB RAM Laptops**:
   - All Kubernetes scenario manifests under `kubernetes/` target namespace `infra-triage-lab`, enforce `ResourceQuota` (`512Mi` max RAM, `1000m` max CPU, `256Mi` ephemeral storage) and `LimitRange`, use `runAsNonRoot: true` (`uid: 10001`), set `activeDeadlineSeconds`, and use `busybox:1.36` (~4 MB image) so scenarios can be tested sequentially without exhausting host RAM or disk.
   - `infrastructure/run_lab_scenarios.py` refuses protected/cloud context patterns (`prod`, `production`, `eks`, `gke`, `aks`, `openshift`, `rosa`, `aro`) and defaults to known local disposable contexts (`kind-*`, `minikube*`, `k3d-*`, `docker-desktop`, etc.).

## Tasks Completed

- **Task 1 (Collector Audit)**: Identified limitations in Phase 1 `collect.py` (manual-only Kubernetes metrics, no quantity parsing, missing current logs on restarted pods, no disk free bytes or failed systemd units on Linux).
- **Task 2 (Automatic Kubernetes Resource Metrics)**: Implemented `kubectl top pod --containers` percentage calculation in `collect.py` + `collectors/units.py`, plus Metrics API (`metrics.k8s.io/v1beta1`) + `kubectl top` fallback in `collectors/kubernetes_collector.py`. Collects CPU %, memory %, restart count, pod phase, container/initContainer termination reason & exit code, warning events, and both current and `--previous` container logs while handling missing metrics cleanly without fabrication.
- **Task 3 (Improved Linux Monitoring)**: Preserved `source, message, cpu, memory, disk, restarts` compatibility in `collect.py` while adding `--details` (`disk_free_bytes`, `failed_services`, `metric_notes`) and modular `collectors/linux_collector.py` (available disk space in bytes/GiB, inodes, mounts, CPU times, swap, journal warnings, and systemd unit failure details).
- **Task 4 (Reproducible Kubernetes Lab Scenarios)**: Created `kubernetes/namespace-quota.yaml`, `kubernetes/README.md`, 8 bounded YAML manifests (`00-healthy-control` through `07-permission-error`) covering all 7 fault families + healthy control, `infrastructure/run_lab_scenarios.py` (offline validator + safe lab runner), and `infrastructure/linux_diagnostics.sh`.
- **Task 5 (Synthetic Fixtures & Automated Tests)**: Created 8 sanitized fixtures under `fixtures/`, retained/verified all `test_collect.py` tests, and added `tests/test_infrastructure.py` covering unit conversions, Metrics API + `kubectl top` fallback, missing limits, OOMKilled/permission fixtures, Linux disk free space/journal/systemd failures, and manifest/context safety checks.

## Files Created

- `collectors/common.py`
- `collectors/kubernetes_collector.py`
- `collectors/linux_collector.py`
- `kubernetes/README.md`
- `kubernetes/namespace-quota.yaml`
- `kubernetes/scenarios/00-healthy-control.yaml`
- `kubernetes/scenarios/01-crashloopbackoff.yaml`
- `kubernetes/scenarios/02-imagepullbackoff.yaml`
- `kubernetes/scenarios/03-oomkilled.yaml`
- `kubernetes/scenarios/04-high-cpu.yaml`
- `kubernetes/scenarios/05-service-connectivity.yaml`
- `kubernetes/scenarios/06-disk-exhaustion.yaml`
- `kubernetes/scenarios/07-permission-error.yaml`
- `infrastructure/run_lab_scenarios.py`
- `infrastructure/linux_diagnostics.sh`
- `fixtures/k8s_pod_oomkilled.json`
- `fixtures/k8s_pod_high_cpu.json`
- `fixtures/k8s_pod_permission.json`
- `fixtures/k8s_metrics_pod.json`
- `fixtures/k8s_top_pod.txt`
- `fixtures/k8s_events_warning.json`
- `fixtures/linux_journal_warnings.jsonl`
- `fixtures/linux_systemctl_failed.json`
- `tests/test_infrastructure.py`
- `ANTIGRAVITY_PHASE2_REPORT.md`

*(Note: `collectors/__init__.py`, `collectors/units.py`, `lab.py`, `test_lab.py`, and `test_phase2.py` are also present in the workspace from Phase 2 co-work with Codex.)*

## Files Modified

- `ai-guide/01-collection/README.md`
- `ai-guide/08-deployment/README.md`
- *(Note: `collect.py` and `test_collect.py` were aligned with Codex's Phase 2 `api.py` nullable-metric and `Details` schema update.)*

## Dependencies Required

- None added. All code uses Python 3.13 standard library (`decimal`, `json`, `re`, `subprocess`, `math`, `os`, `pathlib`) plus existing dependencies in `requirements.txt` (`psutil`, `httpx`, `pytest`). Manifest parsing in `infrastructure/run_lab_scenarios.py` is dependency-free (no `PyYAML` required).

## Tests Executed

1. `python -m pytest -q` (full suite after final edit)
2. `python infrastructure/run_lab_scenarios.py validate`
3. `python collect.py --help`

## Actual Test Results

- `python -m pytest -q`: **59 passed, 2 warnings in 37.35s** (exit code `0`). Warnings are `DeprecationWarning` from Python 3.13 `importlib.metadata` during `test_dashboard.py`.
- `python infrastructure/run_lab_scenarios.py validate`: **exit code `0`**, output: `Validated 8 scenario manifests and namespace quota cleanly.`
- `python collect.py --help`: **exit code `0`**, printed CLI options including `--auto-metrics` and `--details`.

All collector and scenario tests in this run used **mocked command runners and synthetic fixtures** (no live Kubernetes cluster or systemd Linux VM was executed against).

## Bugs Identified

1. During Phase 2 coordination, an initial test draft in `test_collect.py` assumed `collect.collect_detailed` and node-allocatable fallback, which conflicted with Codex's concurrent update to `api.py` (`Snapshot` nullable metrics + `Details` model) and `ANTIGRAVITY.md` (`"Avoid node queries. Use only selected container limits"`).
2. `collectors/kubernetes_collector.py` initially included node allocatable and kubelet `/proxy/stats/summary` lookups, which violated the no-node-queries rule in `ANTIGRAVITY.md`.

## Corrections Made

1. Removed the obsolete test helpers and aligned `collectors/kubernetes_collector.py`, `tests/test_infrastructure.py`, and `ai-guide/01-collection/README.md` with the strict container-limit denominator rule (no node queries, no request/allocatable fallbacks, explicit `None` when limits or metrics are missing or >100%).
2. Re-ran `python -m pytest -q` (`59 passed`), `python infrastructure/run_lab_scenarios.py validate`, and `python collect.py --help` after final edits.

## Integration Requirements for Codex

- `api.py` already accepts `cpu: float | None`, `memory: float | None`, `disk: float | None`, and `details: {pod_phase, disk_free_bytes, failed_services, metric_notes}` (verified via `test_phase2.py` and `tests/test_infrastructure.py`).
- No modifications were made by Antigravity to `engine.py`, `api.py`, `dashboard.py`, `data.py`, `evaluate.py`, `results.json`, `eda.py`, `test_engine.py`, or `test_system.py`.
- Future dashboard/ML integration (Codex-owned) may optionally surface `details.pod_phase`, `details.disk_free_bytes`, `details.failed_services`, and `details.metric_notes` in `dashboard.py` or `eda.py` / `analysis.sql`.

## Remaining Limitations

- **Offline simulation only**: Neither a live `kind`/`minikube` Kubernetes cluster (with Metrics Server) nor a live systemd Linux host (`journalctl`, `systemctl`) was available/executed in this Windows workspace; live cluster validation of `kubernetes/scenarios/*.yaml` and `collect.py --auto-metrics` remains pending.
- **Kubernetes disk %**: `kubectl top` and `metrics.k8s.io/v1beta1` provide CPU and memory usage only, so `disk` remains `None` in Kubernetes `--auto-metrics` mode unless supplied manually via `--disk`.
- **Single-snapshot scope**: Current collection captures one point-in-time sample; post-restart `kubectl top` readings may not reflect the pre-restart peak that triggered an `OOMKilled` event.

## Pending Tasks

- Execute `kubernetes/scenarios/00-healthy-control.yaml` through `07-permission-error.yaml` sequentially on a disposable `kind-lab` or `minikube` cluster with Metrics Server enabled, and compare live `collect.py --auto-metrics --details` captures against `fixtures/`.
- Test `python collect.py --details` on a disposable Fedora/RHEL systemd VM alongside `infrastructure/linux_diagnostics.sh`.

## Codex decisions

1. Keep the CLI on kubectl top for Phase 2. Compare its output with the extended Metrics API collector on the same live workload before consolidating the paths.
2. Keep extended Linux measurements local for now. Add fields to Details once a concrete diagnostic use and unit validation are tested. Inode exhaustion is a useful first candidate.
