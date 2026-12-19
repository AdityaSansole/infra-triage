# Phase 3B · Live infrastructure experiments

**Completed directly by Codex on 18 December 2026.** The filename follows the existing project handoff convention. The report contains aggregate observations only. Private logs, credentials, run IDs, node addresses and local tools stay outside the release.

## Environment and checks

Docker Desktop was initially stopped. Codex started it and created a temporary single-node kind v0.33.0 cluster with Kubernetes v1.37.0 and a dedicated kubeconfig. The Linux amd64 image archive resolved a multi-platform import failure. Metrics Server v0.9.1 used the node's public kubelet certificate and hostname. All five preflight checks passed. Both the Metrics API and kubectl top returned real pod measurements. All eight manifests passed offline validation. The temporary cluster was deleted after capture.

The Debian 13 kind node ran systemd. Both Linux collectors worked there. During the sample, CPU was 45.5%, memory 35.3% and root usage 2.2% according to psutil. The systemd query reported zero failed services and the journal query succeeded. These are Linux node observations in a Docker lab. RHEL and SELinux behavior remain untested.

## Observed outcomes

| Trial | Evidence reviewed |
|---|---|
| Healthy | Ready container, zero restarts, successful health log. CPU 16.82%, memory 1.23% of limits and 2% root usage |
| Crash loop | CrashLoopBackOff, exit 1 and matching current and previous startup error messages |
| Image pull | ImagePullBackOff and registry NotFound for the deliberately missing tag |
| Memory | OOMKilled termination during the workload's bounded 32Mi limit test |
| CPU | Loop consumed 99.999652m against a 100m limit. An earlier 100.101804m observation exceeded the input contract and was excluded |
| Connectivity | Connection refused, running backend, mismatched Service selector and no matching endpoints |
| Disk | The writer stopped with ENOSPC after 8,388,608 bytes on an 8Mi memory-backed volume |
| Permission | Setup exited successfully. The non-root reader received Permission denied for the mode 000 fixture |

After each fault, the lab removed the labeled workload and a fresh healthy pod passed. This verifies replacement recovery. No automated in-place remediation was tested. Of 19 captures, eight were accepted for evaluation, seven served as recovery checks and four were excluded (one over-limit reading and three incomplete startup observations). The review was performed by Codex against explicit evidence criteria. Independent human review remains pending.

## What the models could score

Run `python evaluate_lab.py` with the local reviewed file. The [saved aggregate report](lab_results.json) contains no raw log messages. The training set remained synthetic.

- Only the healthy and high-CPU cases had complete measurements. Both combined classifiers got those two right. Six cases lacked CPU, memory and disk readings, so the deployed path would defer them. Complete-input coverage was 2/8.
- Offline text-only Random Forest predicted 8/8 and logistic regression 7/8. Logistic regression called high CPU a crash. Each class has one observation, and some workload text resembles the synthetic training examples. These counts cannot establish production accuracy.
- Isolation Forest flagged both eligible observations, including the healthy control. One detected fault and one false alert are insufficient for a reliable rate. Low lab memory and disk usage differ from the synthetic baseline.

Next, collect repeated trials with varied wording, workloads and pre-failure resource histories. Evaluate a separate text-only fallback with abstention before changing the deployed model. Keep the original complete-input evaluation for comparison.

## Verification

The final suite passed 95 tests with two dependency deprecation warnings. Two stale tests were updated to exercise the current CLI and modular collectors. The capture and review scripts require evidence checks, preserve unknown measurements, and reject duplicate accepted pod observations. [Reproduction and review procedure](infrastructure/phase3b_runbook.md).
