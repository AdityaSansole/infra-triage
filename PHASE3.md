# Phase 3 · Lab readiness and model comparison

## Antigravity assignment

Phase 3, Infra Triage. Implement a compact read-only lab readiness checker in infrastructure/preflight.py, tests/test_preflight.py and ANTIGRAVITY_PHASE3_REPORT.md ONLY. No edits elsewhere. Check local Docker server, kubectl client and explicit local disposable context, node Ready and Metrics API availability with bounded subprocess timeouts and clear JSON pass/fail/skip outcomes. Never contact a cluster without an explicitly supplied valid local context. No raw logs, identifiers or secrets in report. Test with mocked subprocesses for ready, unavailable, missing executable, timeout, refused context and absent metrics. Run your tests and report. Do not install, change settings, start services, or run workloads. Keep concise and finish promptly. Codex owns ML and final review.

## Codex assignment

Compare Random Forest and logistic regression with identical train/test partitions using text, measurements and both together. Keep the deployed model and original results.json unchanged. Record failure patterns, add regression tests and prepare a separate evaluation path for reviewed lab runs. Verify the readiness checker and report progress in [PROGRESS.md](PROGRESS.md).

## Next Antigravity assignment after readiness passes

Use a verified disposable local cluster with Metrics Server. Begin with the [healthy control and crash loop](kubernetes/README.md). For each independent run, record a unique run ID, UTC observation time, the intentional change, pod state, previous logs where available and the recovery check. Confirm the actual symptom before labeling it. Mask credentials and keep the raw captures under private/. If the workload fails for another reason, record an invalid experiment. Restore the healthy workload and verify it before starting the next trial.

Return a summary of valid runs, missing measurements, unexpected outcomes and remaining blockers. Expand to the other six faults after the first pair is verified. Keep host and container percentages separate. Never substitute zero for missing measurements. Do not commit private evidence.
