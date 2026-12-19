# What the assistant can establish

Release review, 19 December 2026. The evidence covers a single local environment. The strongest finding is a coverage gap. Six of eight Kubernetes trials were missing resource measurements. A useful assistant must handle that situation before it can help with pods that never start.

## Evidence by experiment

| Experiment | Observed result | Limit |
|---|---|---|
| [Synthetic classification](results_release.json) | Random Forest macro-F1 0.932, majority baseline 0.028. CPU recall 10/20 | 480 training rows, 160 test rows and just 16 distinct held-out test messages |
| [Model comparison](comparison.json) | Combined logistic regression scored 0.994 macro-F1 on the same split | Strong synthetic correlations. More independent lab observations are needed before switching models |
| Isolation Forest | Flagged 51/140 simulated faults and 2/20 healthy snapshots | Resource usage alone misses several kinds of failure |
| [Kubernetes trials](lab_results.json) | Complete measurements for 2/8 trials. Both were flagged as anomalous, including the healthy control | One observation per class. The healthy false positive suggests baseline drift |
| [Text-only fallback](fallback_results.json) | Each retrieval method suggested the correct family on 5/6 incomplete cases, withheld one and withheld all six unsupported prompts | Same six lab rows replayed under both methods. All remained review-only |
| [Expanded retrieval](results_release.json) | On 14 queries, TF-IDF hit 11 at rank one and 11 in the top three. MiniLM with FAISS hit 13 and 14 respectively | A relevant category with positive score counts, even if a more specific note would be better |
| Dense triage | 110/160 synthetic rows produced hypotheses. All 110 matched the label. Warm p50 135 ms and p95 373 ms | In-process timing excludes initialization, network, SQL and generation. The other 50 include no-alert decisions |

Each of seven families has two [original notes](notes.tsv) with a public reference. The [original benchmark](results.json) used seven notes. Compare retrieval methods within the same corpus. For example, both modes saw “RAM ceiling exceeded” on the expanded corpus. TF-IDF found no positive relevant match and MiniLM ranked memory first. For “pod stuck restarting”, MiniLM ranked the right family second. An increase in overall recall can still leave an individual engineer without a useful first result.

## Generated diagnoses

[First run](answers_baseline.json) · [Release run](answers_release.json) · [HTTP harness](verify_answers.py)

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

The native suite passed **100 tests** with three Python 3.13 dependency deprecation warnings. An early Compose request arrived before Uvicorn was serving. After adding readiness checks, a fresh Compose deployment passed all three health checks. A memory case persisted across PostgreSQL 16 and API restarts. Streamlit's app test inside the UI container read the live API, displayed four metrics and showed the memory hypothesis. The [walkthrough](DEMO.md) then produced a high-priority memory hypothesis, a review-only memory match and an unsupported USB event. The [SQL query](analysis.sql) counted two deferred snapshots out of those three. The temporary test stack and its synthetic volume were removed.

## Human pilot

One reviewer completed a two-case chat exercise, first with logs alone and then with an assistant note. The assisted case was presented again after an interruption. Each choice was checked against a predetermined first diagnostic step. Timing was bounded by chat delivery checkpoints rather than measured at the click. The comparison is inconclusive. Case difficulty, order and a preselected option could each affect the result. The reviewer's choices, scores and reply windows remain private. No time-saving claim follows from this exercise.

The separate eight-question protocol below has been tested by automation. It still needs independent human sessions. Launch it in the native environment.

```powershell
python -m streamlit run pilot.py --server.address 127.0.0.1 --server.port 8502
```

Each consenting reviewer sees eight unique prompts across four symptom families. Each family contributes one logs-only and one note-assisted question. The order and options vary by seed. The assisted condition displays the curated note and check. It tests decision support with a note, without measuring LLM latency. A wrong answer or timeout receives 120 seconds. The server timer includes rendering and network delay.

For each complete session report correct answers out of four in each mode, timeouts and the difference in mean penalized seconds (assisted minus logs-only). Retain anonymous exports privately with consent. Report incomplete sessions separately. Learning, reading speed, prior experience and the difficulty of the distractors can affect results. A single complete pilot would establish feasibility only. A productivity claim would need independent reviewers, more diverse cases and uncertainty intervals by reviewer.
