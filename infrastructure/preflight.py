"""Read-only lab readiness checker for local Docker, kubectl, disposable context, node Ready, and Metrics API."""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from infrastructure.run_lab_scenarios import ensure_disposable_context

DEFAULT_TIMEOUT_SECONDS = 5.0
MAX_TIMEOUT_SECONDS = 30.0
METRICS_API_PATH = "/apis/metrics.k8s.io/v1beta1"


def _make_outcome(status: str, reason: str, message: str, **extra: int) -> dict[str, Any]:
    outcome: dict[str, Any] = {
        "status": status,
        "reason": reason,
        "message": message,
    }
    outcome.update(extra)
    return outcome


def _validate_timeout(timeout: float | int) -> float:
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
        raise ValueError("Timeout must be a finite number in (0, 30] seconds.")
    value = float(timeout)
    if not math.isfinite(value) or value <= 0 or value > MAX_TIMEOUT_SECONDS:
        raise ValueError(f"Timeout must be > 0 and <= {MAX_TIMEOUT_SECONDS} seconds.")
    return value


def _validate_local_context(context: str) -> tuple[bool, str]:
    if not isinstance(context, str) or not context or context != context.strip() or context.startswith("-"):
        return False, "refused_context"
    try:
        ensure_disposable_context(context, allow_custom=False)
    except SystemExit:
        return False, "refused_context"
    return True, "ok"


def _run_subprocess(
    cmd: list[str],
    timeout: float,
    runner: Callable[..., Any] | None = None,
) -> tuple[int | None, str, str | None]:
    run_fn = runner if runner is not None else subprocess.run
    try:
        proc = run_fn(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError:
        return None, "", "missing_executable"
    except subprocess.TimeoutExpired:
        return None, "", "timeout"
    except subprocess.CalledProcessError as exc:
        return exc.returncode, "", "unavailable"
    except OSError:
        return None, "", "unavailable"

    returncode = getattr(proc, "returncode", 1)
    if returncode != 0:
        return returncode, "", "unavailable"
    stdout = getattr(proc, "stdout", "")
    return 0, stdout if isinstance(stdout, str) else "", None


def check_docker_server(
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    runner: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Check whether the local Docker daemon is reachable without mutating state."""
    bounded = _validate_timeout(timeout)
    _, _, err = _run_subprocess(
        ["docker", "info", "--format", "{{.ServerVersion}}"],
        timeout=bounded,
        runner=runner,
    )
    if err == "missing_executable":
        return _make_outcome("fail", "missing_executable", "docker executable not found.")
    if err == "timeout":
        return _make_outcome("fail", "timeout", "Local Docker server check timed out.")
    if err is not None:
        return _make_outcome("fail", "unavailable", "Local Docker server is unavailable.")
    return _make_outcome("pass", "ok", "Local Docker server is reachable.")


def check_kubectl_client(
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    runner: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Check whether the local kubectl client binary is installed and responsive."""
    bounded = _validate_timeout(timeout)
    _, _, err = _run_subprocess(
        ["kubectl", "version", "--client", "-o", "json"],
        timeout=bounded,
        runner=runner,
    )
    if err == "missing_executable":
        return _make_outcome("fail", "missing_executable", "kubectl executable not found.")
    if err == "timeout":
        return _make_outcome("fail", "timeout", "kubectl client check timed out.")
    if err is not None:
        return _make_outcome("fail", "unavailable", "kubectl client check failed.")
    return _make_outcome("pass", "ok", "kubectl client is available.")


def check_disposable_context(context: str | None) -> dict[str, Any]:
    """Validate an explicitly supplied local disposable context without contacting any cluster."""
    if context is None:
        return _make_outcome(
            "skip",
            "no_context",
            "No explicit local context supplied; cluster checks skipped.",
        )
    valid, reason = _validate_local_context(context)
    if not valid:
        return _make_outcome(
            "fail",
            reason,
            "Refused context: must be an explicit local disposable context.",
        )
    return _make_outcome("pass", "ok", "Context name matches a supported lab pattern.")


def _is_node_ready(node: Any) -> bool:
    if not isinstance(node, dict):
        return False
    status = node.get("status")
    conditions = status.get("conditions") if isinstance(status, dict) else None
    if not isinstance(conditions, list):
        return False
    return any(
        isinstance(cond, dict)
        and cond.get("type") == "Ready"
        and cond.get("status") == "True"
        for cond in conditions
    )


def check_node_ready(
    context: str,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    runner: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Check that all nodes in the validated local disposable context report Ready=True."""
    bounded = _validate_timeout(timeout)
    valid, reason = _validate_local_context(context)
    if not valid:
        return _make_outcome(
            "fail",
            reason,
            "Refused cluster query: context is not a valid local disposable context.",
        )

    _, stdout, err = _run_subprocess(
        ["kubectl", "--context", context, "get", "nodes", "-o", "json"],
        timeout=bounded,
        runner=runner,
    )
    if err == "missing_executable":
        return _make_outcome("fail", "missing_executable", "kubectl executable not found.")
    if err == "timeout":
        return _make_outcome("fail", "timeout", "Node readiness check timed out.")
    if err is not None:
        return _make_outcome("fail", "unavailable", "Unable to query cluster nodes.")

    try:
        payload = json.loads(stdout)
    except (json.JSONDecodeError, TypeError):
        return _make_outcome("fail", "invalid_response", "Invalid JSON returned by node readiness check.")

    items = payload.get("items") if isinstance(payload, dict) else None
    if not isinstance(items, list):
        return _make_outcome("fail", "invalid_response", "Unexpected node list payload.")

    total_nodes = len(items)
    if total_nodes == 0:
        return _make_outcome(
            "fail",
            "no_nodes",
            "Cluster returned zero nodes.",
            ready_nodes=0,
            total_nodes=0,
        )

    ready_nodes = sum(1 for node in items if _is_node_ready(node))
    if ready_nodes == total_nodes:
        return _make_outcome(
            "pass",
            "ok",
            f"Cluster nodes are Ready ({ready_nodes}/{total_nodes}).",
            ready_nodes=ready_nodes,
            total_nodes=total_nodes,
        )
    return _make_outcome(
        "fail",
        "node_not_ready",
        f"Cluster nodes are not Ready ({ready_nodes}/{total_nodes}).",
        ready_nodes=ready_nodes,
        total_nodes=total_nodes,
    )


def check_metrics_api(
    context: str,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    runner: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Check whether Kubernetes Metrics API (metrics.k8s.io/v1beta1) is available."""
    bounded = _validate_timeout(timeout)
    valid, reason = _validate_local_context(context)
    if not valid:
        return _make_outcome(
            "fail",
            reason,
            "Refused cluster query: context is not a valid local disposable context.",
        )

    _, stdout, err = _run_subprocess(
        ["kubectl", "--context", context, "get", "--raw", METRICS_API_PATH],
        timeout=bounded,
        runner=runner,
    )
    if err == "missing_executable":
        return _make_outcome("fail", "missing_executable", "kubectl executable not found.")
    if err == "timeout":
        return _make_outcome("fail", "timeout", "Metrics API check timed out.")
    if err is not None:
        return _make_outcome("fail", "metrics_unavailable", "Metrics API (metrics.k8s.io/v1beta1) is unavailable.")

    try:
        payload = json.loads(stdout)
    except (json.JSONDecodeError, TypeError):
        return _make_outcome("fail", "invalid_response", "Invalid JSON returned by Metrics API check.")

    resources = payload.get("resources") if isinstance(payload, dict) else None
    resource_names = {
        res.get("name")
        for res in resources
        if isinstance(res, dict) and isinstance(res.get("name"), str)
    } if isinstance(resources, list) else set()

    if "pods" not in resource_names:
        return _make_outcome(
            "fail",
            "metrics_unavailable",
            "Metrics API discovery did not advertise pod metrics.",
        )

    return _make_outcome("pass", "ok", "Metrics API discovery advertises pod metrics.")


def run_preflight(
    context: str | None = None,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    runner: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Run all read-only lab readiness checks and return a sanitized JSON-serializable report."""
    bounded = _validate_timeout(timeout)

    docker_check = check_docker_server(timeout=bounded, runner=runner)
    kubectl_check = check_kubectl_client(timeout=bounded, runner=runner)
    context_check = check_disposable_context(context)

    if context is None:
        node_check = _make_outcome(
            "skip",
            "no_context",
            "Skipped because no explicit local context was supplied.",
        )
        metrics_check = _make_outcome(
            "skip",
            "no_context",
            "Skipped because no explicit local context was supplied.",
        )
    elif context_check["status"] != "pass":
        node_check = _make_outcome(
            "skip",
            "refused_context",
            "Skipped because supplied context was refused.",
        )
        metrics_check = _make_outcome(
            "skip",
            "refused_context",
            "Skipped because supplied context was refused.",
        )
    elif kubectl_check["status"] != "pass":
        node_check = _make_outcome(
            "skip",
            "kubectl_unavailable",
            "Skipped because kubectl client is unavailable.",
        )
        metrics_check = _make_outcome(
            "skip",
            "kubectl_unavailable",
            "Skipped because kubectl client is unavailable.",
        )
    else:
        assert context is not None
        node_check = check_node_ready(context=context, timeout=bounded, runner=runner)
        if node_check["reason"] in {"missing_executable", "timeout", "unavailable"}:
            metrics_check = _make_outcome(
                "skip",
                "cluster_unavailable",
                "Skipped because cluster API was unreachable.",
            )
        else:
            metrics_check = check_metrics_api(context=context, timeout=bounded, runner=runner)

    checks = {
        "docker_server": docker_check,
        "kubectl_client": kubectl_check,
        "context": context_check,
        "node_ready": node_check,
        "metrics_api": metrics_check,
    }
    summary = {
        "pass": sum(1 for item in checks.values() if item["status"] == "pass"),
        "fail": sum(1 for item in checks.values() if item["status"] == "fail"),
        "skip": sum(1 for item in checks.values() if item["status"] == "skip"),
    }
    if summary["fail"] > 0:
        overall_status = "fail"
    elif summary["skip"] > 0:
        overall_status = "skip"
    else:
        overall_status = "pass"

    return {
        "schema_version": "1",
        "overall_status": overall_status,
        "ready_for_lab": overall_status == "pass",
        "context_supplied": context is not None,
        "context_valid": context_check["status"] == "pass",
        "timeout_seconds": bounded,
        "summary": summary,
        "checks": checks,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read-only lab readiness checker for local Docker, kubectl, disposable context, node Ready, and Metrics API."
    )
    parser.add_argument(
        "--context",
        default=None,
        help="Explicit local disposable kubeconfig context (if omitted, cluster checks are skipped).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT_SECONDS,
        help=f"Bounded subprocess timeout in seconds (0 < timeout <= {MAX_TIMEOUT_SECONDS:g}, default {DEFAULT_TIMEOUT_SECONDS:g}).",
    )
    args = parser.parse_args(argv)

    try:
        report = run_preflight(context=args.context, timeout=args.timeout)
    except ValueError as exc:
        parser.error(str(exc))

    print(json.dumps(report, indent=2))
    return 1 if report["overall_status"] == "fail" else 0


if __name__ == "__main__":
    raise SystemExit(main())
