# Disposable Kubernetes Lab Scenarios

All scenarios run exclusively inside the isolated `infra-triage-lab` namespace with strict `ResourceQuota`, `LimitRange`, non-root `securityContext`, and `activeDeadlineSeconds` bounds designed for an ~8 GB RAM laptop.

> [!CAUTION]
> Never apply these manifests to a production or shared cluster. Always verify `kubectl config current-context` points to a local disposable cluster (`kind`, `minikube`, `k3d`, or `docker-desktop`).

## 1. Initialize the isolated namespace and quota

```powershell
kubectl --context kind-lab apply -f kubernetes/namespace-quota.yaml
```

## 2. Scenarios included

| File | Fault family | Mechanism | Safety bound |
|---|---|---|---|
| `00-healthy-control.yaml` | Normal control | Sleeps cleanly after printing `health check passed` | `32Mi` RAM, `300s` deadline |
| `01-crashloopbackoff.yaml` | CrashLoopBackOff | Exits with status `1` on startup | `32Mi` RAM, `300s` deadline |
| `02-imagepullbackoff.yaml` | ImagePullBackOff | References non-existent tag `busybox:nonexistent-triage-tag-404` | `32Mi` RAM, `300s` deadline |
| `03-oomkilled.yaml` | OOMKilled | Allocates bounded string inside `32Mi` memory limit | Cgroup OOM at `32Mi`, `300s` deadline |
| `04-high-cpu.yaml` | High CPU | Busy loop capped by `100m` CPU limit | `100m` CPU limit, `180s` deadline |
| `05-service-connectivity.yaml` | Network | Service selector `version: v2-missing` mismatches backend `version: v1` | Loopback cluster service only, `300s` deadline |
| `06-disk-exhaustion.yaml` | Disk full | Writes `16Mi` into an isolated `8Mi` `emptyDir` volume (never host disk) | `8Mi` `emptyDir` `sizeLimit`, `180s` deadline |
| `07-permission-error.yaml` | Permission | Unprivileged UID `10001` reads a `000` mode fixture file | `runAsNonRoot: true`, `180s` deadline |

## 3. Collect evidence with `collect.py`

After applying a scenario (run one or two scenarios at a time on 8 GB RAM):

```powershell
kubectl --context kind-lab apply -f kubernetes/scenarios/01-crashloopbackoff.yaml
python collect.py --context kind-lab --namespace infra-triage-lab --pod triage-crashloop --container app --auto-metrics --details
```

## 4. Clean up immediately after capturing observations

```powershell
python infrastructure/run_lab_scenarios.py cleanup --context kind-lab
```

Cleanup targets pods and services labeled `app.kubernetes.io/part-of=infra-triage-lab` in the lab namespace. It leaves the namespace, quota and unrelated resources intact.
