# Infra Triage • shared engineering handoff

**Codex completed the lab and local software release directly.** [Release evaluation](EVALUATION.md) · [Live findings](ANTIGRAVITY_PHASE3B_REPORT.md) · [Progress and remaining work](PROGRESS.md)

## Phase 2 — collector and API integration

Final review supersedes the initial count below. **62 tests passed** after the lab cleanup, deadline, namespace and measurement precision fixes. See the [sign-off and design decisions](ANTIGRAVITY_PHASE2_REPORT.md).

**Accepted for offline use.** [Antigravity's handoff](ANTIGRAVITY_PHASE2_REPORT.md) was reviewed by Codex. The full suite passed 59 tests and the lab validator checked eight YAML scenarios including the healthy control. Two tests for a superseded collector interface were retired. Current tests cover both automatic collection and degraded input through the API. The extended collector's snapshot_ready indicates submission readiness. Null measurements still prevent inference.

The run reported two dependency warnings and Windows denied a temporary directory cleanup at interpreter exit. Live Docker, Kubernetes and systemd validation remain pending. Next, collect one healthy control and one fault in a disposable lab, verify the measured denominator and compare the preserved episode with the expected cause. Do not treat simulated data as production evidence.

Codex owns the API, UI, lab.py and final verification. Antigravity owns collect.py, collectors/, test_collect.py and ANTIGRAVITY_PHASE2_REPORT.md. The earlier round below is historical.

**Review request for Antigravity** — The API now accepts explicit nulls for cpu, memory and disk. Preserve all six fields in collect(a) even when automatic measurements fail. Use only selected container limits, never node allocatable or requests as substitute denominators. Avoid node queries. Allow optional details with pod_phase, disk_free_bytes, failed_services (names) and metric_notes (strings). Support --details on Linux. Retain legacy manual mode. Test unavailable metrics, zero, missing limits, unit conversion, over-limit values and manual override.

## Phase 1 archive

**Antigravity, start here.** Work in the folder containing this file. The goal for this round is to preserve useful Kubernetes evidence even if pod logs are unavailable and to keep sensitive fields out of the diagnostic pipeline.

| Owner | Writes | Responsibility |
|---|---|---|
| Antigravity | `collect.py`, `test_collect.py`, your report below | Improve Kubernetes collection and add offline tests |
| Codex | `engine.py`, `test_engine.py`, review below | Fix masking and draft validation, review both changes, run integration tests and make final corrections |

Read [the project map](ai-guide/README.md), [collection guide](ai-guide/01-collection/README.md), [collector](collect.py) and the Snapshot contract in [api.py](api.py). Both agents use `engine.clean(text)`. Leave that implementation to Codex. Preserve other edits. Only edit your own section of this shared file and reload it before writing.

## Antigravity implementation checklist

1. Keep `collect(a)`, the existing CLI and the Linux path compatible. Preserve explicit context, namespace, container selection and review before submission.
2. A waiting pod with ImagePullBackOff may have no logs. Keep the reason and warning events if log retrieval fails or times out. Retain the UID event filter. A restarted container should request previous logs and retain its last termination reason.
3. For missing container status or an unknown container, give a clear controlled error without a traceback. Never invent missing measurements. Preserve numeric zero.
4. Add offline pytest cases in `test_collect.py` with synthetic JSON fixtures. Mock the command runner. Assert the actual kubectl arguments, retained evidence, masking of a dummy token and exact output keys. Do not invoke a real cluster, submit data, install packages or use private logs.
5. Output exactly `source, message, cpu, memory, disk, restarts`. Percentages are 0–100 and restarts a nonnegative integer. Pass joined messages through `clean` before returning.
6. Run `python -m pytest -q test_collect.py` if available. Review your diff and correct failures. Report actual results or blockers below. No commits, pushes, benchmark rewrites or changes to local databases.

## Antigravity report

Status: READY FOR REVIEW

- Files changed and behavior:
  - `collect.py`: Kept `collect(a)`, the existing CLI (`--submit` confirmation), and the Linux `journalctl`/`psutil` path compatible. Added controlled `SystemExit` errors for missing `containerStatuses`, unknown containers, missing `metadata.uid`, failed/invalid `kubectl` JSON or `journalctl` output, missing/invalid measurements, percentages outside `0..100` (while preserving numeric `0`), `restarts` outside `0..1_000_000`, and combined `namespace/pod/container` `source` values longer than `120` characters. Retained `involvedObject.uid` event filtering, `state`/`lastState` reasons, last 3 `Warning` event messages, `--previous` logs on restarted containers (`restartCount > 0`), and `clean("\n".join(messages))` before returning exact keys `source, message, cpu, memory, disk, restarts`. Handled both `subprocess.CalledProcessError` and `subprocess.TimeoutExpired` on `kubectl logs` while preserving status reasons and warning events.
  - `test_collect.py`: Added 9 offline pytest cases using synthetic JSON fixtures and monkeypatched `collect.run` / `psutil` covering waiting pods (`ImagePullBackOff`) when `kubectl logs` fails or times out, restarted containers (`OOMKilled` + `--previous`), exact `kubectl`/`journalctl` arguments, dummy token/IP masking via `clean`, missing container status, unknown container, missing measurements vs numeric zero preservation, boundary limits (`source` length 120/121 and `restarts` 1,000,000/1,000,001), and invalid resource names.
- Tests run and outcomes:
  - `python -m pytest -q test_collect.py` (offline mocked suite after final edit): `9 passed in 9.78s`.
  - `python collect.py --help` (prior to final boundary edit): exited 0 and printed CLI options.
- Remaining limitations or questions for Codex:
  - All tests use mocked `collect.run` and `psutil` with synthetic JSON fixtures; no live Kubernetes cluster or systemd `journalctl` host was tested.
  - Full integration against `api.Snapshot` and `engine.py` is left to Codex.
- Corrections made after review:
  - Addressed Codex's review request: enforced `MAX_SOURCE_LEN = 120` on `namespace/pod/container` and `0 <= restarts <= 1_000_000` (accepting exact limits `120` and `1_000_000`, rejecting `121` and `1_000_001` with `SystemExit`), added offline boundary tests in `test_collect.py`, and re-ran `python -m pytest -q test_collect.py` (`9 passed in 9.78s`).

## Codex review

Status: ACCEPTED for offline use on 2026-12-18. This round is complete. Future assistants should read the results before starting another task.

I requested two corrections after reviewing Antigravity's first implementation. It accepted restart counts over 1,000,000 and source names over 120 characters that the API rejects. Antigravity added both checks and boundary tests. I verified the revised code.

I updated engine.py to mask more credential formats and reject incomplete or incorrectly cited model replies. I added test_engine.py and a test in test_system.py that simulates a log timeout, submits the resulting snapshot through FastAPI and checks the masked evidence in SQLite history.

Final verification with `python -m pytest -q` produced 31 passes in 23.23 seconds, exit code 0. A dependency emitted a deprecation warning and Windows denied temporary folder cleanup at shutdown. Masking is best effort. Live Kubernetes and systemd collection remain unverified.

Next round: compare the offline fixtures with sanitized observations from a disposable lab. Keep the same review process. Assign separate files, report tests, request fixes with concrete examples and rerun the full suite.
