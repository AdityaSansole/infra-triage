# Antigravity assignment · Phase 3B

Work on milestones 13–15 in [PROGRESS.md](PROGRESS.md). Read [the previous review](ANTIGRAVITY_PHASE3_REPORT.md), [lab guide](kubernetes/README.md) and [collection contract](ai-guide/01-collection/README.md). The readiness checker is already built. Codex owns model comparisons, API, dashboard and final review.

## Current assignment

1. Run `python infrastructure/preflight.py` without a context, then `kubectl config get-contexts -o name`. Report only availability and counts. Do not disclose local identifiers.
2. If Docker is unavailable or no verified disposable context exists, mark live work BLOCKED. Do not install software, start services or change settings. Continue offline with step 3.
3. Prepare `infrastructure/phase3b_runbook.md` with exact commands for the healthy control and crash loop using actual names from the manifests. Include how to verify pod metrics, capture current and previous logs, confirm the intended failure, restore the healthy workload and check recovery. Include a blank run record template and criteria for rejecting mislabeled runs. Validate manifests with `python infrastructure/run_lab_scenarios.py validate`. Do not put examples in the real dataset.
4. Write `ANTIGRAVITY_PHASE3B_REPORT.md` with checks, observed outcomes, limitations, valid run counts and next action. Mark the offline work READY FOR CODEX REVIEW separately from the live status. Edit only these two documents in this assignment. No commits or changes to source, benchmarks or private data.

## Later live stage

Wait for a verified disposable lab before applying workloads. A context name alone cannot establish that it is disposable. Use an explicit context and check actual pod metrics. Start with a healthy control, then a crash loop and recovery. Expand to image pull, memory, CPU, connectivity, disk and permissions only after that pair is verified. Verify systemd on a separate Linux lab host.

Keep reviewed observations in `private/reviewed.jsonl` using the schema in PROGRESS.md. One independent run per ID. Preserve missing values as null. Keep UTC time, change, evidence, recovery and rejected runs separately keyed by ID. Do not share credentials, raw logs or machine identifiers in the report.
