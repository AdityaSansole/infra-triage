# Seven-day engineering lab

## Start with the support question

Can an engineer reach a defensible next check faster without accepting more incorrect diagnoses? Optimize for correct decisions, coverage and time. Track the service impact separately from the error name. Start with a local replay, one Linux capture and two Kubernetes failures. Then compare your observations with the [seven reproduced fault scenarios](ANTIGRAVITY_PHASE3B_REPORT.md).

The [Red Hat CEE role](https://redhat.wd5.myworkdayjobs.com/en-US/Jobs/job/Apprentice---Associate-Data-Scientist--AI---Data-_R-061138) values hands-on support, communication, AI experiments, SQL and statistics. A failure analysis and a short customer update demonstrate these together. A portfolio cannot establish certification or eligibility.

**Planning estimates.** Two CPU cores and 8 GB RAM for sequential local work. Prefer four cores, 16 GB RAM and 20 GB free disk for containers, a small cluster and local models. No GPU required. Use Git, Python, a terminal and a browser. For the lab use a disposable Fedora or RHEL VM with systemd, kubectl and a local kind or minikube cluster. Keep Docker, Ollama and the cluster off when memory is constrained. No OpenShift subscription is needed for this lab.

## Day 1 — Trace one case

Run the README baseline. In /docs send POST /triage with the following JSON.

```json
{"source":"lab/api","message":"OOMKilled memory limit","cpu":42,"memory":98,"disk":56,"restarts":3}
```

Open GET /history. Locate the same ID. Follow Snapshot validation into clean(), then diagnose(), then the SQL insert. Change the text to an unrelated message while keeping metrics unchanged. Explain why retrieval can block a plausible classification. Record what would disprove memory-limit exhaustion. A restart delay describes behavior. It does not establish why the process exited.

**Checkpoint:** write a support update. “The container was terminated for memory pressure. We still need the previous peak, configured limit and node events to distinguish a workload issue from node pressure. Please confirm whether requests failed during the restart.”

## Day 2 — Collect independent evidence

Run `python collect.py` in the systemd lab. It reads recent journal warnings as JSON, samples host CPU for one second, measures memory and root disk and defaults service restarts to zero. Supply a known count with --restarts. Use --submit only with the API on the same lab machine. Review the preview. Never use production logs. Multiline logs, tokens in URLs and unusual secret formats need manual review.

For Kubernetes, use a dedicated lab namespace with read-only get for pods and pods/log plus list for events. Check the intended context. Use `kubectl --context kind-lab -n lab top pod demo --containers` if Metrics Server is available. Divide millicores by CPU limit in millicores and memory working set by memory limit in the same units, multiplying by 100. Use the appropriate filesystem's used percentage. Do not invent absent values or silently clip out-of-range data. With no current sample, retain the event for offline analysis. The API accepts explicit nulls for missing percentages and defers resource scoring. A text-only match can suggest a source for review. Host percentages and limit-relative percentages are distinct populations.

```text
python collect.py --context kind-lab --namespace lab --pod demo --container app --cpu 32 --memory 64 --disk 41 --submit
```

Numbers above illustrate syntax. The collector obtains pod status, recent logs or previous logs, and up to three warning messages by pod UID. Manual mode takes three percentages. Use --auto-metrics for container CPU and memory against configured limits. Disk is supplied separately. A current sample after restart can hide the earlier peak. Capture a time series separately. A single joined message can mix unrelated warnings.

| Scenario | Controlled experiment in a disposable lab | Confirm or challenge the hypothesis |
|---|---|---|
| CrashLoopBackOff | Pod with restartPolicy Always and a command exiting 1 | Inspect previous logs, exit code and probes. Compare a working command |
| ImagePullBackOff | Reference a nonexistent image tag | Separate manifest unknown from registry authorization or DNS errors |
| OOMKilled | Use a bounded memory test inside a low-limit container | Check termination reason, memory peak, node events and cgroup memory.events |
| High CPU | Run brief bounded work with a CPU limit | Check throttling deltas and latency. Compare healthy batch work |
| Service connectivity | Use a mismatched selector on a lab Service | Compare EndpointSlices with labels and direct pod access |
| Disk full | Replay ENOSPC or use a tiny isolated temporary volume | Compare free inodes and blocks. Never fill the host disk |
| Permission | Read an inaccessible fixture as an unprivileged user | Compare uid, mode, path traversal and AVC records. Keep SELinux enabled |

Example in a pre-created disposable namespace, using a cluster named kind-lab. Run only there. Use new names and retain observations before cleanup.

```text
kubectl --context kind-lab -n lab run triage-crash --image=busybox:1.36 --restart=Always --command -- sh -c "echo startup-error && exit 1"
kubectl --context kind-lab -n lab run triage-image --image=busybox:absent-triage-tag --restart=Always
kubectl --context kind-lab -n lab describe pod triage-image
kubectl --context kind-lab -n lab logs triage-crash --previous
kubectl --context kind-lab -n lab get events --sort-by=.metadata.creationTimestamp
kubectl --context kind-lab -n lab delete pod triage-crash triage-image
```

Record run_id, environment, timestamps, injected change, observed symptom, verified cause, resolution and recovery evidence privately. Keep a healthy control and unrelated warning for each run. A failed injection is an invalid experiment. Verify restoration. For external diversity, inspect [Loghub Linux](https://github.com/logpai/loghub) for parser drift after reviewing dataset terms. Do not treat its lines as labeled Kubernetes outcomes.

## Day 3 — Analyze before modeling

Run `python eda.py`. It reports missingness, exact duplicates, medians, recurring messages and Spearman correlations. Synthetic training has 480 unique numeric snapshots but only 16 messages. The median restart count is four for both memory and crash cases. Compare those groups by memory. Explain why restarts alone cannot distinguish them. Execute analysis.sql against PostgreSQL to identify recurring categories by hour and resource. Count independent incidents by grouping adjacent repeats before reporting outage counts.

The actual SQLAlchemy table is `cases(id INTEGER PRIMARY KEY, created_utc VARCHAR NOT NULL, evidence JSON NOT NULL, result JSON NOT NULL)`. The key is generated. Evidence contains source, message, cpu, memory, disk and restarts. Result stores prediction, vote, anomaly, severity, status, source note, draft and optional similarity or error. Each submission inserts a new immutable-by-API snapshot. SQLite is convenient for one person. Compose uses PostgreSQL for concurrent access.

For real time series migrate to these relations. Keep collection time separate from ingest time.

| Table | Keys and useful fields |
|---|---|
| resources | resource_id PK, cluster, namespace, pod_uid, container, unique on cluster/pod_uid/container |
| observations | observation_id PK, resource_id FK, observed_at timestamptz, source_kind, masked_message, event_uid, unique deduplication key |
| measurements | resource_id FK, observed_at, metric, value, unit, denominator, PK across resource/time/metric |
| incidents | incident_id PK, resource_id FK, opened_at, closed_at, impact, verified_cause, run_id |
| incident_evidence | incident_id FK, observation_id FK, composite PK |
| chunks | chunk_id PK, url, section, revision, content_hash, license, embedding_version |
| diagnoses | diagnosis_id PK, incident_id FK, model_version, prompt_version, prediction, elapsed_ms, draft |
| citations | diagnosis_id FK, chunk_id FK, rank, score, composite PK on diagnosis/chunk |
| reviews | review_id PK, diagnosis_id FK, reviewer, correctness, resolution, reviewed_at |

Index resource and descending observation time, plus open incidents. Keep the vector index rebuildable from versioned chunks.

## Day 4 — Learn the models

Read data.py and engine.py side by side. Character TF-IDF weights distinctive fragments of 3–5 characters within words. This tolerates spelling variants. The ColumnTransformer appends four numeric fields. Each Random Forest tree learns splits from a randomized sample. Averaging tree probabilities gives the displayed score. It is uncalibrated. Compare against a keyword rule and regularized logistic regression before asserting a complex model is worthwhile.

Isolation Forest learns only the 60 healthy training rows. Random splits tend to isolate unusual points quickly. The 5% setting determines a training threshold. It gives no guarantee about future false alarms. A missing image can have normal CPU and RAM. Keep the anomaly flag independent. Next compare against fixed thresholds, rolling median deviations and per-workload forests with restart deltas, error rate and throttling. Train on healthy periods, tune on separate validation runs and freeze before testing.

## Day 5 — Retrieve and generate

Read notes.tsv. A pair of hand-written notes per topic keeps provenance inspectable. The keyword index uses word and bigram TF-IDF. MiniLM contextualizes text into 384 values. With normalized vectors, FAISS exact inner product ranks by cosine similarity. Compare the rank of “RAM ceiling exceeded” under both modes. No approximate index is necessary for fourteen vectors.

No-alert requires a normal vote of at least 0.55 and no anomaly. Otherwise the top note must agree with the predicted class, vote must reach 0.40 and similarity must reach 0.08 lexical or 0.25 semantic. Disk hypotheses also require capacity-related wording. These are provisional heuristics. Four restarts or a resource at 95% makes an accepted hypothesis high priority. Other accepted cases are medium. Unknowns go to review. A cumulative restart count can overstate urgency. Replace it with a windowed delta plus impact and affected replicas.

Only an accepted note enters the optional prompt. The app copies the recommended check from the curated note, binds the citation ID to its own URL and rejects malformed drafts. Citation membership cannot prove factual support. Text is untrusted and the generator has no execution tools. Add negative queries, contradictory logs and prompt-injection fixtures. Expand later by ingesting allowed documentation sections, preserving version, license, URL and heading. Split at headings around 300 tokens with 40-token overlap, deduplicate hashes, add hard negatives and compare hybrid ranking against both baselines.

## Day 6 — Evaluate like a support team

Run pytest and evaluate.py. Inspect results_current.json and compare it with results_release.json. Repeated rows within one message family are dependent. For a credible follow-up keep each run and workload in one partition, test on later unseen runs, measure per-class precision and recall and bootstrap whole runs. Compare text-only, metrics-only and combined models. For rare failures use average precision against prevalence plus false alerts per host-hour and detection delay. Here incident prevalence is 87.5%, so average precision 0.945 needs context.

Pre-register fresh queries with expected chunk IDs. Include unanswerable questions. Report Hit@1, Hit@3, reciprocal rank and false answers on unknowns. For each generated response score these separately as 0 or 1: correct symptom, hypothesis consistent with evidence, every claim supported, useful safe check, appropriate uncertainty. Two reviewers should score blindly and reconcile disagreements. Count unsafe advice separately. Report abstention and accuracy among answered cases together. Record time from HTTP submission to final response, separating cold and warm runs and timeouts. The main benchmark times inference and retrieval. [The HTTP evaluation](EVALUATION.md) also includes SQL and generation.

For an A/B study, randomly assign matched cases within engineer to source-only or assisted review. Counterbalance order and avoid showing one person the same case twice. Primary endpoint is time to a correct next check, counting failures at a predeclared time cap. Guardrail is incorrect or unsafe recommendations. Pilot first to estimate variance, choose a meaningful effect and plan sample size. Compare paired differences with a permutation test and bootstrap a 95% interval by engineer. Report uncertainty and avoid productivity claims from a single user.

## Day 7 — Deliver a reproducible demo

Follow [the deployment demo](DEMO.md). Run `docker compose config --quiet`, `docker compose build api` and `docker compose up -d --wait` with Docker running and DB_PASSWORD set to a fresh local alphanumeric secret in the shell. PostgreSQL stays internal. The API and UI bind only to loopback on the host. This profile uses keyword search. Ollama on the host is outside the API container's loopback. Use native mode for generation. Stop with `docker compose down`. The named volume retains cases.

For GitHub publish only this directory after reviewing the file list and licenses. Suggested repo name is infra-triage. Add a screenshot of an abstention, anonymized reproduction notes and a model card with benchmark limitations. Record a two-minute walkthrough covering one successful case, one missed CPU case and one uncertain case. Ask another engineer to try it and turn the feedback into an issue.

**Beyond week one:** add Prometheus range queries, cron-based collection, drift checks and analyst feedback. For Kubernetes deployment separate UI and API Deployments with internal Services, use a private PostgreSQL instance, a Secret, resource limits, readiness probes, restricted service accounts and port-forwarding. Give the API no cluster permissions. Run collection separately. Test on OpenShift with a non-root arbitrary UID. Introduce Ansible only after a reviewed allowlist, dry run, explicit approval bound to target and change, rollback and audit log. Never turn LLM text into a shell command.
