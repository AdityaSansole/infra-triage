"""Kubernetes pod, event, log, and automatic Metrics API / kubectl top collector."""
from __future__ import annotations

import json
import math
import subprocess
from typing import Any, Callable

from masking import clean
from collectors.common import (
    MAX_SOURCE_LEN,
    calculate_percentage,
    parse_bytes,
    parse_cpu_millicores,
    run as default_run,
    validate_k8s_name,
    validate_percent,
    validate_restarts,
)


def _load_json(runner: Callable[..., str], label: str, *args: str) -> dict[str, Any]:
    try:
        data = json.loads(runner(*args))
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise SystemExit(f"Failed to retrieve {label} with kubectl.") from exc
    except (json.JSONDecodeError, TypeError) as exc:
        raise SystemExit(f"Invalid JSON returned for {label}.") from exc
    if not isinstance(data, dict):
        raise SystemExit(f"Unexpected {label} payload from kubectl.")
    return data


def _try_load_json(runner: Callable[..., str], *args: str) -> tuple[dict[str, Any] | None, str | None]:
    try:
        raw = runner(*args)
        data = json.loads(raw)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        return None, type(exc).__name__
    except (json.JSONDecodeError, TypeError):
        return None, "InvalidJSON"
    if not isinstance(data, dict):
        return None, "UnexpectedPayload"
    return data, None


def _find_container_status(pod: dict[str, Any], pod_name: str, container_name: str) -> dict[str, Any]:
    pod_status = pod.get("status")
    statuses = pod_status.get("containerStatuses") if isinstance(pod_status, dict) else None
    if not isinstance(statuses, list) or not statuses:
        raise SystemExit(f"Missing container status for pod '{pod_name}'.")
    status = next((c for c in statuses if isinstance(c, dict) and c.get("name") == container_name), None)
    if status is None:
        raise SystemExit(f"Unknown container '{container_name}' in pod '{pod_name}'.")
    return status


def _extract_container_resources(pod: dict[str, Any], container_name: str) -> dict[str, dict[str, float | None]]:
    spec = pod.get("spec")
    containers = spec.get("containers") if isinstance(spec, dict) else None
    target = None
    if isinstance(containers, list):
        target = next((c for c in containers if isinstance(c, dict) and c.get("name") == container_name), None)

    resources = target.get("resources") if isinstance(target, dict) and isinstance(target.get("resources"), dict) else {}
    limits = resources.get("limits") if isinstance(resources.get("limits"), dict) else {}
    requests = resources.get("requests") if isinstance(resources.get("requests"), dict) else {}

    def _safe_parse(parser: Callable[[Any], float], val: Any) -> float | None:
        if val is None:
            return None
        try:
            return parser(val)
        except ValueError:
            return None

    return {
        "requests": {
            "cpu_millicores": _safe_parse(parse_cpu_millicores, requests.get("cpu")),
            "memory_bytes": _safe_parse(parse_bytes, requests.get("memory")),
            "ephemeral_storage_bytes": _safe_parse(parse_bytes, requests.get("ephemeral-storage")),
        },
        "limits": {
            "cpu_millicores": _safe_parse(parse_cpu_millicores, limits.get("cpu")),
            "memory_bytes": _safe_parse(parse_bytes, limits.get("memory")),
            "ephemeral_storage_bytes": _safe_parse(parse_bytes, limits.get("ephemeral-storage")),
        },
    }


def _extract_status_details(status: dict[str, Any]) -> dict[str, Any]:
    state = status.get("state") if isinstance(status.get("state"), dict) else {}
    last_state = status.get("lastState") if isinstance(status.get("lastState"), dict) else {}

    waiting = state.get("waiting") if isinstance(state.get("waiting"), dict) else {}
    terminated = state.get("terminated") if isinstance(state.get("terminated"), dict) else {}
    last_terminated = last_state.get("terminated") if isinstance(last_state.get("terminated"), dict) else {}

    reasons: list[str] = []
    for state_obj in (state, last_state):
        for detail in state_obj.values():
            if isinstance(detail, dict) and detail.get("reason"):
                reasons.append(str(detail["reason"]))

    termination_reason = terminated.get("reason") or last_terminated.get("reason")
    termination_exit_code = (
        terminated.get("exitCode")
        if terminated.get("exitCode") is not None
        else last_terminated.get("exitCode")
    )
    termination_signal = (
        terminated.get("signal")
        if terminated.get("signal") is not None
        else last_terminated.get("signal")
    )

    return {
        "name": status.get("name"),
        "ready": status.get("ready"),
        "started": status.get("started"),
        "restart_count": status.get("restartCount"),
        "state_keys": list(state.keys()),
        "last_state_keys": list(last_state.keys()),
        "waiting_reason": waiting.get("reason"),
        "waiting_message": clean(str(waiting["message"])) if waiting.get("message") else None,
        "termination_reason": termination_reason,
        "termination_exit_code": termination_exit_code,
        "termination_signal": termination_signal,
        "reasons": reasons,
    }


def _parse_kubectl_top_output(raw: str, pod_name: str, container_name: str) -> tuple[float | None, float | None]:
    for line in raw.splitlines():
        parts = line.split()
        if not parts:
            continue
        if parts[0].upper() in {"POD", "NAME", "CONTAINER"}:
            continue
        if len(parts) >= 4 and parts[0] == pod_name and parts[1] == container_name:
            cpu_raw, mem_raw = parts[2], parts[3]
        elif len(parts) == 3 and parts[0] == container_name:
            cpu_raw, mem_raw = parts[1], parts[2]
        else:
            continue
        cpu_m = None
        mem_b = None
        try:
            cpu_m = parse_cpu_millicores(cpu_raw)
        except ValueError:
            cpu_m = None
        try:
            mem_b = parse_bytes(mem_raw)
        except ValueError:
            mem_b = None
        return cpu_m, mem_b
    return None, None


def _collect_auto_usage(
    runner: Callable[..., str],
    context: str,
    namespace: str,
    pod_name: str,
    container_name: str,
) -> dict[str, Any]:
    """Query Kubernetes Metrics API first, then fall back to kubectl top."""
    notes: list[str] = []
    metrics_path = f"/apis/metrics.k8s.io/v1beta1/namespaces/{namespace}/pods/{pod_name}"
    metrics_json, api_err = _try_load_json(runner, "kubectl", "--context", context, "get", "--raw", metrics_path)
    if metrics_json and isinstance(metrics_json.get("containers"), list):
        entry = next(
            (c for c in metrics_json["containers"] if isinstance(c, dict) and c.get("name") == container_name),
            None,
        )
        if entry and isinstance(entry.get("usage"), dict):
            usage = entry["usage"]
            cpu_m = None
            mem_b = None
            try:
                if usage.get("cpu") is not None:
                    cpu_m = parse_cpu_millicores(usage["cpu"])
            except ValueError:
                notes.append("Unparseable CPU quantity from Metrics API.")
            try:
                if usage.get("memory") is not None:
                    mem_b = parse_bytes(usage["memory"])
            except ValueError:
                notes.append("Unparseable memory quantity from Metrics API.")
            if cpu_m is not None or mem_b is not None:
                return {
                    "source": "metrics-api",
                    "cpu_millicores": cpu_m,
                    "memory_bytes": mem_b,
                    "notes": notes,
                }
        notes.append(f"Container '{container_name}' absent from PodMetrics response.")
    elif api_err:
        notes.append(f"Metrics API unavailable ({api_err}); attempting kubectl top fallback.")

    try:
        top_out = runner(
            "kubectl", "--context", context, "-n", namespace,
            "top", "pod", pod_name, "--containers", "--no-headers",
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        notes.append(f"kubectl top unavailable ({type(exc).__name__}).")
        return {"source": "unavailable", "cpu_millicores": None, "memory_bytes": None, "notes": notes}

    cpu_m, mem_b = _parse_kubectl_top_output(top_out, pod_name, container_name)
    if cpu_m is None and mem_b is None:
        notes.append(f"No container usage row matched '{container_name}' in kubectl top output.")
        return {"source": "unavailable", "cpu_millicores": None, "memory_bytes": None, "notes": notes}
    return {"source": "kubectl-top", "cpu_millicores": cpu_m, "memory_bytes": mem_b, "notes": notes}


def collect_kubernetes(
    *,
    context: str,
    namespace: str,
    pod: str,
    container: str,
    cpu: float | int | None = None,
    memory: float | int | None = None,
    disk: float | int | None = None,
    auto_metrics: bool = False,
    runner: Callable[..., str] = default_run,
) -> dict[str, Any]:
    """Collect Kubernetes pod status, events, logs, and optional Metrics API resource usage.

    Uses only the selected container's resources.limits as percentage denominators (never node
    allocatable or requests, and avoids node queries). Missing or out-of-range percentages stay
    None in the API snapshot while retaining pod status, events, and logs.
    """
    validate_k8s_name(pod, "pod")
    validate_k8s_name(namespace, "namespace")
    validate_k8s_name(container, "container")
    validate_k8s_name(context, "context")

    source = f"{namespace}/{pod}/{container}"
    if len(source) > MAX_SOURCE_LEN:
        raise SystemExit(f"Combined source length {len(source)} exceeds {MAX_SOURCE_LEN} characters.")

    manual_cpu = validate_percent("cpu", cpu) if cpu is not None else None
    manual_memory = validate_percent("memory", memory) if memory is not None else None
    manual_disk = validate_percent("disk", disk) if disk is not None else None

    k = ["kubectl", "--context", context, "-n", namespace]
    pod_obj = _load_json(runner, "pod", *k, "get", "pod", pod, "-o", "json")
    status = _find_container_status(pod_obj, pod, container)
    restarts = validate_restarts(status.get("restartCount"))

    metadata = pod_obj.get("metadata")
    uid = metadata.get("uid") if isinstance(metadata, dict) else None
    if not isinstance(uid, str) or not uid.strip():
        raise SystemExit(f"Missing metadata.uid for pod '{pod}'.")

    events_obj = _load_json(
        runner, "events", *k, "get", "events", "--field-selector", f"involvedObject.uid={uid}", "-o", "json"
    )

    pod_status_raw = pod_obj.get("status") if isinstance(pod_obj.get("status"), dict) else {}
    pod_phase = clean(str(pod_status_raw["phase"])) if isinstance(pod_status_raw.get("phase"), str) and pod_status_raw["phase"].strip() else None

    container_details = _extract_status_details(status)
    init_statuses = [
        _extract_status_details(item)
        for item in pod_status_raw.get("initContainerStatuses", [])
        if isinstance(item, dict)
    ]

    messages: list[str] = list(container_details["reasons"])
    for init_item in init_statuses:
        for reason in init_item["reasons"]:
            messages.append(f"init:{init_item.get('name')}:{reason}")
    if pod_phase:
        messages.append(f"phase={pod_phase}")

    warning_events: list[dict[str, Any]] = []
    warning_messages: list[str] = []
    items = events_obj.get("items")
    if isinstance(items, list):
        for event in items:
            if not isinstance(event, dict) or event.get("type") != "Warning":
                continue
            raw_msg = event.get("message")
            if not raw_msg:
                continue
            masked_evt_msg = clean(str(raw_msg))
            warning_messages.append(str(raw_msg))
            warning_events.append({
                "type": "Warning",
                "reason": event.get("reason"),
                "message": masked_evt_msg,
                "count": event.get("count"),
                "last_timestamp": event.get("lastTimestamp") or event.get("eventTime"),
            })
    messages.extend(warning_messages[-3:])

    log_base = [*k, "logs", pod, "-c", container, "--tail=8", "--since=10m"]
    current_log_raw: str | None = None
    previous_log_raw: str | None = None
    current_err: str | None = None
    previous_err: str | None = None

    try:
        raw_cur = runner(*log_base)
        current_log_raw = raw_cur if raw_cur else ""
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        current_err = type(exc).__name__

    if restarts > 0:
        try:
            raw_prev = runner(*log_base, "--previous")
            previous_log_raw = raw_prev if raw_prev else ""
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            previous_err = type(exc).__name__

    if (restarts == 0 and current_err) or (restarts > 0 and not current_log_raw and not previous_log_raw and (current_err or previous_err)):
        print("Logs unavailable. Retaining status and events.")

    if current_log_raw:
        messages.append(current_log_raw)
    if previous_log_raw and previous_log_raw != current_log_raw:
        messages.append(previous_log_raw)

    masked_message = clean("\n".join(messages)) or "no event"

    resources = _extract_container_resources(pod_obj, container)
    cpu_millicores: float | None = None
    memory_bytes: float | None = None
    cpu_percent: float | None = manual_cpu
    memory_percent: float | None = manual_memory
    disk_percent: float | None = manual_disk
    cpu_denominator: str | None = "manual" if manual_cpu is not None else None
    memory_denominator: str | None = "manual" if manual_memory is not None else None
    disk_denominator: str | None = "manual" if manual_disk is not None else None
    metric_notes: list[str] = []
    metric_source = "manual" if all(v is not None for v in (manual_cpu, manual_memory, manual_disk)) else "unavailable"

    if auto_metrics:
        if disk_percent is None:
            metric_notes.append("disk percentage is unavailable in Kubernetes auto-metrics mode.")
        if cpu_percent is None or memory_percent is None:
            usage = _collect_auto_usage(runner, context, namespace, pod, container)
            cpu_millicores = usage["cpu_millicores"]
            memory_bytes = usage["memory_bytes"]
            metric_notes.extend(usage["notes"])
            auto_src = usage["source"]

            if cpu_percent is None and cpu_millicores is not None:
                limit_cpu = resources["limits"]["cpu_millicores"]
                if limit_cpu and limit_cpu > 0:
                    raw_cpu_pct = calculate_percentage(cpu_millicores, limit_cpu)
                    if raw_cpu_pct is not None and 0 <= raw_cpu_pct <= 100:
                        cpu_percent = raw_cpu_pct
                        cpu_denominator = "container_limit"
                    elif raw_cpu_pct is not None:
                        metric_notes.append(f"cpu usage ({raw_cpu_pct}%) is outside 0..100 for container '{container}'.")
                else:
                    metric_notes.append(f"cpu limit missing for container '{container}'; cpu set to None.")

            if memory_percent is None and memory_bytes is not None:
                limit_mem = resources["limits"]["memory_bytes"]
                if limit_mem and limit_mem > 0:
                    raw_mem_pct = calculate_percentage(memory_bytes, limit_mem)
                    if raw_mem_pct is not None and 0 <= raw_mem_pct <= 100:
                        memory_percent = raw_mem_pct
                        memory_denominator = "container_limit"
                    elif raw_mem_pct is not None:
                        metric_notes.append(f"memory usage ({raw_mem_pct}%) is outside 0..100 for container '{container}'.")
                else:
                    metric_notes.append(f"memory limit missing for container '{container}'; memory set to None.")

            if any(v is not None for v in (manual_cpu, manual_memory, manual_disk)) and auto_src != "unavailable":
                metric_source = f"{auto_src}+manual"
            elif auto_src != "unavailable":
                metric_source = auto_src
            elif any(v is not None for v in (manual_cpu, manual_memory, manual_disk)):
                metric_source = "partial-manual"

    missing_metrics = [
        name
        for name, value in (("cpu", cpu_percent), ("memory", memory_percent), ("disk", disk_percent))
        if value is None
    ]

    api_details: dict[str, Any] = {}
    if pod_phase:
        api_details["pod_phase"] = pod_phase
    cleaned_notes = [clean(n) for n in metric_notes if clean(n)]
    if cleaned_notes:
        api_details["metric_notes"] = cleaned_notes

    snapshot: dict[str, Any] = {
        "source": source,
        "message": masked_message,
        "cpu": cpu_percent,
        "memory": memory_percent,
        "disk": disk_percent,
        "restarts": restarts,
    }
    if api_details:
        snapshot["details"] = api_details

    conditions = [
        {
            "type": c.get("type"),
            "status": c.get("status"),
            "reason": c.get("reason"),
            "message": clean(str(c["message"])) if c.get("message") else None,
        }
        for c in pod_status_raw.get("conditions", [])
        if isinstance(c, dict)
    ]

    details = {
        "collector": "kubernetes",
        "target": {
            "context": context,
            "namespace": namespace,
            "pod": pod,
            "container": container,
            "source": source,
        },
        "pod_status": {
            "phase": pod_phase,
            "reason": pod_status_raw.get("reason"),
            "message": clean(str(pod_status_raw["message"])) if pod_status_raw.get("message") else None,
            "conditions": conditions,
        },
        "container_status": container_details,
        "init_container_statuses": init_statuses,
        "resources": resources,
        "metrics": {
            "source": metric_source,
            "cpu_millicores": cpu_millicores,
            "memory_bytes": memory_bytes,
            "cpu_percent": cpu_percent,
            "memory_percent": memory_percent,
            "disk_percent": disk_percent,
            "cpu_denominator": cpu_denominator,
            "memory_denominator": memory_denominator,
            "disk_denominator": disk_denominator,
            "missing_metrics": missing_metrics,
            "notes": cleaned_notes,
        },
        "events": warning_events[-10:],
        "logs": {
            "current": clean(current_log_raw) if current_log_raw else None,
            "current_error": current_err,
            "previous": clean(previous_log_raw) if previous_log_raw else None,
            "previous_error": previous_err,
        },
        "masked_message": masked_message,
    }

    return {
        "snapshot": snapshot,
        "snapshot_ready": True,
        "snapshot_blockers": [],
        "details": details,
    }
