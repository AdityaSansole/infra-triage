[Infra Triage](../README.md)

# Data collection and preprocessing

Run commands from the repository root. [collect.py](../collect.py) captures one observation at a time. Preview the payload and review it for sensitive data before allowing storage.

## Collect a snapshot

Use `python collect.py --details` on a systemd lab host. For a disposable Kubernetes context, try the following after deploying the [lab scenarios](DEPLOYMENT.md#disposable-kubernetes-lab-scenarios).

```powershell
python collect.py --context kind-lab --namespace infra-triage-lab --pod triage-high-cpu --container app --auto-metrics
```

CPU and memory use the chosen container's usage divided by its configured limit. A missing limit, unavailable sample or value outside 0–100 produces an unknown measurement. Supply `--disk` only with a measured percentage. Add `--submit` to review the payload before storing it on the local API. The dashboard lists missing fields and may show a text-only suggestion for review. A real zero remains zero.

Run `python infrastructure/lab.py cpu` to preview a bounded standalone JSON example without contacting Kubernetes. Run `python infrastructure/run_lab_scenarios.py validate` for the separate YAML suite with a healthy control. Use one lab variant at a time.

## Interpreting Kubernetes measurements

The CLI reads `kubectl top pod --containers` and selects the requested container. The separate [Kubernetes collector](../collectors/kubernetes_collector.py) can query the Metrics API directly and fall back to `kubectl top`. Neither source supplies filesystem utilization. Leave disk usage unknown unless you measured the relevant mount.

The [unit parser](../collectors/units.py) converts CPU to cores and memory to bytes before dividing usage by the matching container limit. For example, `125m` against `0.5` cores is 25%, and `256Mi` against `1Gi` is 25%. Requests and node capacity are never substitute limits. The parser checks the range before rounding, so even a small burst above 100% remains unknown. Inspect `details.metric_notes` for the reason.

The CLI filters events by pod UID to avoid mixing evidence from a replacement pod with the same name. After a restart, compare current and previous logs with the termination reason. A low memory sample from the new process cannot rule out an earlier out-of-memory termination.

## From source to snapshot

1. On Linux, read recent journal warnings and sample CPU, memory and root filesystem usage. Supply a known service restart count with `--restarts`. Its default is zero.
2. On Kubernetes, select the context, namespace, pod and container. Inspect container state, restart count, pod events and available logs. Automatic collection can include previous logs following a restart.
3. [Masking](../triage/masking.py) replaces common credential patterns and IPv4 addresses, normalizes whitespace and keeps up to 1,200 characters. Unusual secret formats can survive. Check the result manually.
4. Validate the [snapshot contract](API.md). Missing measurements stay null. Host percentages and container percentages have different denominators. A root filesystem reading may say little about a separate application mount.

## Training and analysis

[triage/data.py](../triage/data.py) generates 60 training rows and 20 test rows per class across seven faults and a healthy class. The split uses separate pairs of message templates and seeds 42 and 95. Metrics depend on the simulated label, so they can make classification easier than in the lab.

The classifier represents log text with character TF-IDF using 3–5 character fragments. The combined model adds CPU, memory, disk and restart count. Run `python -m evaluation.eda` to inspect missing values, recurring messages, medians and correlations. Keep any output drawn from local history private.
