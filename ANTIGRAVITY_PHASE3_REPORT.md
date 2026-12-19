# Phase 3 readiness review

**Offline checks accepted. Live lab blocked.** Antigravity implemented infrastructure/preflight.py and tests/test_preflight.py. Its CLI reached its individual usage quota before writing a report. Codex completed this review, tightened the pod metrics requirement and added a node-only regression test.

On 18 December 2026, `python infrastructure/preflight.py` found kubectl installed and Docker unavailable. No Kubernetes contexts were configured. The context, node and Metrics API checks were skipped. No workloads were started. The full offline suite passed 90 tests in 19.66 seconds and reported two dashboard dependency deprecation warnings.

Once a disposable local context exists, verify its target independently. The name check alone cannot prove where it points. Run `python infrastructure/preflight.py --context kind-lab` with the verified name. Check the JSON ready_for_lab field. Pod metrics discovery alone cannot prove that a sample is available. Confirm a live reading for a healthy pod before comparing experiments.

Continue with [the healthy and crash-loop trials](PHASE3.md). Preserve raw data locally. Codex will review the resulting data and rerun the comparisons.
