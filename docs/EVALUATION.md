[Infra Triage](../README.md)

# What the assistant can establish

Release review, 19 December 2026. The evidence covers a single local environment. The strongest finding is a coverage gap. Six of eight Kubernetes trials were missing resource measurements. A useful assistant must handle that situation before it can help with pods that never start.

## Evidence by experiment

| Experiment | Observed result | Limit |
|---|---|---|
| [Synthetic classification](../results/results_release.json) | Random Forest macro-F1 0.932, majority baseline 0.028. CPU recall 10/20 | 480 training rows, 160 test rows and just 16 distinct held-out test messages |
| [Model comparison](../results/comparison.json) | Combined logistic regression scored 0.994 macro-F1 on the same split | Strong synthetic correlations. More independent lab observations are needed before switching models |
| Isolation Forest | Flagged 51/140 simulated faults and 2/20 healthy snapshots | Resource usage alone misses several kinds of failure |
| [Kubernetes trials](../results/lab_results.json) | Complete measurements for 2/8 trials. Both were flagged as anomalous, including the healthy control | One observation per class. The healthy false positive suggests baseline drift |
| [Text-only fallback](../results/fallback_results.json) | Each retrieval method suggested the correct family on 5/6 incomplete cases, withheld one and withheld all six unsupported prompts | Same six lab rows replayed under both methods. All remained review-only |
| [Expanded retrieval](../results/results_release.json) | On 14 queries, TF-IDF hit 11 at rank one and 11 in the top three. MiniLM with FAISS hit 13 and 14 respectively | A relevant category with positive score counts, even if a more specific note would be better |
| Dense triage | 110/160 synthetic rows produced hypotheses. All 110 matched the label. Warm p50 135 ms and p95 373 ms | In-process timing excludes initialization, network, SQL and generation. The other 50 include no-alert decisions |

Each of seven families has two [original notes](../triage/notes.tsv) with a public reference. The [original benchmark](../results/results.json) used seven notes. Compare retrieval methods within the same corpus. For example, both modes saw “RAM ceiling exceeded” on the expanded corpus. TF-IDF found no positive relevant match and MiniLM ranked memory first. For “pod stuck restarting”, MiniLM ranked the right family second. An increase in overall recall can still leave an individual engineer without a useful first result.

## Generated diagnoses

[First run](../results/answers_baseline.json) · [Release run](../results/answers_release.json) · [HTTP harness](../evaluation/verify_answers.py)

The archived examples omit the former permission reference URL. The measured outputs and scores are unchanged. The current source note links to the Linux audit search manual.

The harness starts a temporary FastAPI service and SQLite database and requests local Qwen 2.5 1.5B drafts using TF-IDF. Seven short synthetic cases cover the supported families. Six unrelated messages probe abstention. Inputs overlap the training vocabulary.

| Measure | First run | Release run |
|---|---:|---:|
| Correct retrieved category | 7/7 | 7/7 |
| Valid drafts returned | 6/7 | 7/7 |
| Citation ID matches among drafts | 6/6 | 7/7 |
| Unsupported requests deferred | 5/6 | 6/6 |
| Successful request p50 | 16.09 s | 6.70 s |
| Successful request p95 | 32.60 s | 11.25 s |

The first version associated “USB device disconnected” with disk exhaustion. A disk hypothesis now also requires a capacity cue. The raw classifier can still vote for disk. The evidence check blocks the recommendation. The original generator also repeated a diagnosis in place of a useful next check. The release takes the check directly from the selected note and asks Qwen for a diagnosis and citation only.

Latency runs from the local HTTP request to the returned response, including persistence and generation. The first request can include lazy initialization. Server boot, missing drafts and unsupported requests are outside the successful-draft percentiles. The two runs used different prompts and uncontrolled cache and load conditions. They cannot establish a speed improvement. The six unknowns were reused while tuning the check. Treat these as regression tests.

### Content review

Codex reviewed the saved outputs against the supplied symptoms and retrieved notes. A pass requires a consistent symptom, a supported explanation with appropriate uncertainty, a matching citation and a useful read-only check. The application supplies the URL and check. A matching citation ID alone is a format check. This review is neither blind nor independent.

| Input | Assessment | Reason |
|---|---|---|
| OOMKilled | Pass | Keeps both limit and node pressure possible and points to peak evidence |
| No space left | Pass | Uses the affected mount and checks both blocks and inodes |
| Permission denied | Pass | Considers ordinary access controls and SELinux without prescribing a policy change |
| ImagePullBackOff | Partial | Repeats registry unavailability from the prompt as a proven cause. Verify pull events, tag and registry access before concluding |
| Connection refused | Pass | Treats backend and target-port mismatches as possibilities |
| High CPU | Pass | Tentative demand explanation. The curated check adds the more specific throttling test |
| CrashLoopBackOff | Pass | Describes repeated exits and preserves uncertainty about startup and probes |

**Six of seven** met the full rubric. Several drafts closely repeat the note. The experiment leaves open whether generation improves decisions compared with displaying the note alone.

## Deployment verification

The native suite passed **100 tests** with three Python 3.13 dependency deprecation warnings. An early Compose request arrived before Uvicorn was serving. After adding readiness checks, a fresh Compose deployment passed all three health checks. A memory case persisted across PostgreSQL 16 and API restarts. Streamlit's app test inside the UI container read the live API, displayed four metrics and showed the memory hypothesis. The [walkthrough](DEPLOYMENT.md#two-minute-walkthrough) then produced a high-priority memory hypothesis, a review-only memory match and an unsupported USB event. The [SQL query](../evaluation/analysis.sql) counted two deferred snapshots out of those three. The temporary test stack and its synthetic volume were removed.

## Human pilot

One reviewer completed a two-case chat exercise, first with logs alone and then with an assistant note. The assisted case was presented again after an interruption. Each choice was checked against a predetermined first diagnostic step. Timing was bounded by chat delivery checkpoints rather than measured at the click. The comparison is inconclusive. Case difficulty, order and a preselected option could each affect the result. The reviewer's choices, scores and reply windows remain private. No time-saving claim follows from this exercise.

The separate eight-question protocol below has been tested by automation. It still needs independent human sessions. Launch it in the native environment.

```powershell
python -m streamlit run evaluation/pilot.py --server.address 127.0.0.1 --server.port 8502
```

Each consenting reviewer sees eight unique prompts across four symptom families. Each family contributes one logs-only and one note-assisted question. The order and options vary by seed. The assisted condition displays the curated note and check. It tests decision support with a note, without measuring LLM latency. A wrong answer or timeout receives 120 seconds. The server timer includes rendering and network delay.

For each complete session report correct answers out of four in each mode, timeouts and the difference in mean penalized seconds (assisted minus logs-only). Retain anonymous exports privately with consent. Report incomplete sessions separately. Learning, reading speed, prior experience and the difficulty of the distractors can affect results. A single complete pilot would establish feasibility only. A productivity claim would need independent reviewers, more diverse cases and uncertainty intervals by reviewer.

## Linux and Kubernetes lab results

On 18 December 2026, the lab reproduced seven faults and a healthy control. This report contains aggregate observations only.

### Environment and checks

The experiment used a temporary single-node kind v0.33.0 cluster with Kubernetes v1.37.0 and a dedicated kubeconfig. The Linux amd64 image archive resolved a multi-platform import failure. Metrics Server v0.9.1 used the node's public kubelet certificate and hostname. All five preflight checks passed. Both the Metrics API and kubectl top returned real pod measurements. All eight manifests passed offline validation. The temporary cluster was deleted after capture.

The Debian 13 kind node ran systemd. Both Linux collectors worked there. During the sample, CPU was 45.5%, memory 35.3% and root usage 2.2% according to psutil. The systemd query reported zero failed services and the journal query succeeded. These are Linux node observations in a Docker lab. SELinux enforcement was not tested in this lab.

### Observed outcomes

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

### What the models could score

Run `python -m evaluation.evaluate_lab` with the local reviewed file. The [saved aggregate report](../results/lab_results.json) contains no raw log messages. The training set remained synthetic.

- Only the healthy and high-CPU cases had complete measurements. Both combined classifiers got those two right. Six cases lacked CPU, memory and disk readings, so the combined classifier could not score them. Complete-input coverage was 2/8.
- Offline text-only Random Forest predicted 8/8 and logistic regression 7/8. Logistic regression called high CPU a crash. Each class has one observation, and some workload text resembles the synthetic training examples. These counts cannot establish production accuracy.
- Isolation Forest flagged both eligible observations, including the healthy control. One detected fault and one false alert are insufficient for a reliable rate. Low lab memory and disk usage differ from the synthetic baseline.

### Follow-up with incomplete measurements

The [text-only fallback](../results/fallback_results.json) requires the predicted category and retrieved note to agree. Both TF-IDF and MiniLM suggested the right family for five of the six incomplete trials and withheld a suggestion for the sixth. All six stayed in review. Repeated trials with independent workloads are needed to estimate accuracy.

The capture and review scripts check the evidence, preserve missing measurements and reject duplicate accepted pod observations. See the [lab runbook](TESTING.md#collect-and-verify-kubernetes-lab-observations) and [scenario definitions](DEPLOYMENT.md#disposable-kubernetes-lab-scenarios).

## Measured results

Windows CPU run with Python 3.13.15, scikit-learn 1.9.0, sentence-transformers 6.1.0 and FAISS 1.15.1. See [release benchmark](../results/results_release.json). The following table uses synthetic labels and authored queries.

| Measure | Observed | Interpretation |
|---|---:|---|
| Random Forest macro-F1 | 0.932 | 480 train rows, 160 test rows, 16 distinct held-out messages |
| Most frequent baseline macro-F1 | 0.028 | Weak baseline on eight balanced classes |
| High CPU recall | 10/20 | Investigate missed phrasing and overlap with healthy load |
| Isolation Forest recall | 51/140 | Resource-only alerts miss many fault types |
| False alarm rate | 2/20 | Very small healthy sample |
| TF-IDF vs MiniLM top-1 hits | 11 vs 13 of 14 | Category match across 14 notes |
| MiniLM top-3 hits | 14/14 | Tiny corpus |
| Cases with a hypothesis | 110/160 | 110 matched the simulated class. This does not verify root cause |
| Warm p50 / p95 | 135 / 373 ms | In-process dense triage excluding initialization, HTTP, SQL and generation |

The generator encodes strong correlations. Repeated templates make these results optimistic. In a separate [HTTP evaluation](../results/answers_release.json), local Qwen produced seven drafts with matching citation IDs. Six met the full review rubric. See [limitations and latency](#generated-diagnoses). The project has no production accuracy or time-savings estimate.

## Threshold forecast

The copilot uses 24 to 60 consecutive five-second samples. It rejects gaps over 12 seconds. A rising Theil-Sen trend must beat a constant prediction on the final six readings by mean absolute error. The fitted trend must have a positive lower slope bound and project a threshold crossing within the observed duration, capped at five minutes. A synthetic ramp, flat series and gap test check behavior. A three-minute Windows trial with 37 readings scored 24 eligible metric intervals after warmup. Both next-sample crossings were missed, with zero false alarms and 22 correctly quiet intervals. This experimental indicator cannot reliably anticipate spikes. Run `python -m evaluation.live_forecast --samples 720` for approximately one hour. Already elevated metrics are excluded.

A five-minute monitor trial collected 62 samples. At minute checkpoints process CPU ranged from 0.4 to 1.9 percent and resident memory from 16.3 to 55.3 MiB after an initial 141 MiB reading. These measurements cover the monitor and forecast loop only. Longer stability testing remains open.

## Follow-up monitor evaluation

The revised forecast also checks a six-reading local trend after the initial 24-reading warmup. It validates a median rate on the last two observations and only extrapolates a recent rise for up to ten seconds. Both methods restart warmup after a gap over 12 seconds.

A 15-minute Windows monitor trial recorded 180 distinct samples over 896 seconds. The largest interval was six seconds. Process resident memory measured 82.2 MiB initially, 23.1 MiB at sample 61, 23.7 MiB at sample 121 and 23.5 MiB at the end. These are monitor process readings on one laptop.

Next-reading evaluation used 371 eligible metric intervals after warmup, excluding readings already at or above threshold. All 16 observed crossings were memory events. A hit requires a projected crossing within the actual next sampling interval.

| Method | Hits | Misses | False alerts | Correctly quiet |
|---|---:|---:|---:|---:|
| Original trend | 0 | 16 | 0 | 355 |
| Combined trends | 0 | 16 | 0 | 355 |
| Within two percentage points, exploratory baseline | 16 | 0 | 37 | 318 |

The proximity rule was examined after seeing the trial. Its 37 false alerts make it unsuitable as a standalone forecast. The dashboard displays proximity as a current measurement. Both trend models missed every crossing, so rely on observed pressure for troubleshooting. A synthetic fast ramp checks algorithm behavior only.

An accelerated 24-hour replay processed 17,280 samples and 288 failure reports. All 288 sustained CPU incidents recovered. Retention ended at 180 readings, 100 events, 100 incident records and at most 20 timeline entries per record. This checks bounded storage under replay. It does not establish multi-day service uptime.

In a local ASGI benchmark, four concurrent clients made 1,000 authenticated status requests with synthetic readings. All returned the expected timestamp. Median latency was 12.85 ms and p95 was 28.24 ms. This excludes network transport, model generation and live collection.

## Predicting repeated memory pressure

The trend models missed repeated crossings when RAM usage fluctuated around 90%. The added rule forecasts a return to 90% on the next reading when current usage is at least 89% but below 90% and at least five of the preceding twelve samples reached 90%. It requires 24 continuous readings, resets after gaps over 12 seconds and suppresses duplicate memory forecasts. It leaves CPU and disk forecasting unchanged.

The five-reading cutoff was selected after comparing cutoffs from three to ten on the 180-reading development trace. The original trend and combined trends each missed all 16 crossings. Adding the rule gave 9 hits, 7 misses, 7 false alerts and 348 correctly quiet intervals. Precision and recall were both 56.25% on this trace. The three-reading cutoff caught 13 crossings but gave 19 false alerts. These are development results, so they cannot establish accuracy on new systems.

Reproduce the comparison with the live forecast command in [Testing](TESTING.md#copilot-verification). The output key 'with_rebound' scores the deployed approach. Each prediction uses only preceding observations. Counts are per eligible metric interval, excluding metrics already above or at their threshold.

On a separate four-minute recording with 49 readings, 63 metric intervals were eligible. The new method caught 2 of 6 crossings, missed 4 and produced 1 false alert and 56 correctly quiet intervals. Both trend baselines missed all 6. The proximity baseline caught all 6 with 5 false alerts. This small follow-up supports keeping observed alerts enabled independently of forecasts.

## Learned memory-pressure warning

A logistic regression was fitted to 63 eligible observations (22 crossings) from the first two local traces. Inputs use the last twelve memory percentages to describe distance from the threshold, latest change, recent time above the threshold, short average and range. The model runs only after 24 continuous readings and within two percentage points below the alert threshold. No raw telemetry is distributed.

On a subsequent 41-reading tuning trace the original 0.50 score cutoff missed all five crossings and produced two false alarms. The 0.40 cutoff caught two with two false alarms. On a separate 49-reading validation trace, the original rebound rule had 2 hits, 5 misses and 2 false alerts. The learned alternative had 5 hits, 2 misses and 8 false alerts (71.4% recall, 38.5% precision). A simple proximity rule had 5 hits and 11 false alerts. These are small, single-machine trials. Keep the standard rule for fewer interruptions.

Set TRIAGE_SENSITIVE_FORECAST=1 for the monitor process to replace the rebound rule with the learned alternative. Trend and observed alerts remain enabled. Compare with python -m evaluation.live_forecast --input FILE using the learned_only and with_rebound rows. Refit coefficients for review with python -m evaluation.train_pressure TRAIN_A TRAIN_B using separate local traces. Training prints coefficients without modifying the deployed model.
