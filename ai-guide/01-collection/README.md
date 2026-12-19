# 01 · Collection

[Project map](../README.md) · [Collector](../../collect.py) · [Unit helpers](../../collectors/units.py) · [Input validation](../../api.py)

**Goal** — Turn a reviewed observation into one API snapshot (`source`, `message`, `cpu`, `memory`, `disk`, `restarts`, plus optional `details`).

| Mode | Collected automatically | Supplied by the operator |
|---|---|---|
| Linux (`collect.py`) | Journal warnings (`journalctl`), CPU %, memory %, root disk %, and optional `--details` (`disk_free_bytes`, failed systemd service names) | Service restarts (`--restarts`, defaulting to `0`) |
| Kubernetes (`--auto-metrics`) | Pod phase/status, termination reason, warning events, current and previous container logs, plus CPU % and memory % via `kubectl top pod --containers` (or `collectors.kubernetes_collector` Metrics API) | Context, namespace, pod, container, and optional manual metric overrides (`--cpu`, `--memory`, `--disk`) |

## Resource percentage calculation

1. **CPU %**: `(usage_cores / container_limit_cores) * 100`, rounded to 2 decimals. Parses `n` (nanocores), `u` (microcores), `m` (millicores), and cores.
2. **Memory %**: `(usage_bytes / container_limit_bytes) * 100`, rounded to 2 decimals. Parses binary (`Ki`/`KiB`, `Mi`/`MiB`, `Gi`/`GiB`, ...) and decimal (`k`/`kB`, `M`/`MB`, `G`/`GB`, ...) units.
3. **Strict denominator rule**: Uses **only** the selected container's `spec.containers[].resources.limits` (never node allocatable capacity or `resources.requests`, and avoids node queries).
4. **Missing or over-limit values**: Missing metrics (`cpu`, `memory`, or `disk`) and values outside `0..100` are returned as `None` with an explanation in `details.metric_notes`—never clipped and never fabricated. `api.Snapshot` accepts explicit nulls and preserves the incident in SQLite for human review.

## Usage examples

```powershell
# Linux host with extended details (disk_free_bytes + failed_services)
python collect.py --details

# Kubernetes pod with automatic kubectl top metrics and current/previous logs
python collect.py --context kind-lab --namespace infra-triage-lab --pod triage-oomkilled --container app --auto-metrics --details
```

**Check changes** — Run `python -m pytest -q test_collect.py test_phase2.py tests/test_infrastructure.py`.
