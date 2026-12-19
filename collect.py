"""One-shot lab collectors. Review output locally before sending any data."""
import argparse
import json
import math
import re
import subprocess
import psutil
import httpx
from collectors.units import (
    compute_usage_percent,
    find_container_limits,
    parse_cpu_cores,
    parse_failed_services,
    parse_memory_bytes,
    parse_top_pod_containers,
)
from masking import clean


MAX_RESTARTS = 1_000_000
MAX_SOURCE_LEN = 120


def run(*args):
    return subprocess.check_output(args, text=True, timeout=20).strip()


def _is_valid_percent(value):
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(value)
        and 0 <= value <= 100
    )


def _validate_percent(name, value):
    if not _is_valid_percent(value):
        raise SystemExit(f"{name} must be a percentage between 0 and 100.")
    return value


def _validate_auto_percent(name, value, notes):
    if value is None:
        return None
    if not _is_valid_percent(value):
        notes.append(f"manual {name} value is outside 0..100 or invalid; returned None.")
        return None
    return value


def _validate_restarts(value):
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MAX_RESTARTS:
        raise SystemExit(f"restarts must be an integer between 0 and {MAX_RESTARTS}.")
    return value


def _load_json(label, *args):
    try:
        data = json.loads(run(*args))
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise SystemExit(f"Failed to retrieve {label} with kubectl.") from exc
    except (json.JSONDecodeError, TypeError) as exc:
        raise SystemExit(f"Invalid JSON returned for {label}.") from exc
    if not isinstance(data, dict):
        raise SystemExit(f"Unexpected {label} payload from kubectl.")
    return data


def _find_container_status(pod, pod_name, container_name):
    pod_status = pod.get("status")
    statuses = pod_status.get("containerStatuses") if isinstance(pod_status, dict) else None
    if not isinstance(statuses, list) or not statuses:
        raise SystemExit(f"Missing container status for pod '{pod_name}'.")
    status = next((c for c in statuses if isinstance(c, dict) and c.get("name") == container_name), None)
    if status is None:
        raise SystemExit(f"Unknown container '{container_name}' in pod '{pod_name}'.")
    return status


def _fetch_logs(base_cmd, pod_name, container_name, previous=False):
    log_args = [
        *base_cmd,
        "logs",
        pod_name,
        "-c",
        container_name,
        "--tail=8",
        "--since=10m",
        *(["--previous"] if previous else []),
    ]
    try:
        return run(*log_args)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        print("Logs unavailable. Retaining status and events.")
        return ""


def _resolve_k8s_auto_metrics(a, base_cmd, pod, notes):
    raw_cpu = getattr(a, "cpu", None)
    raw_memory = getattr(a, "memory", None)
    raw_disk = getattr(a, "disk", None)

    cpu = _validate_auto_percent("cpu", raw_cpu, notes) if raw_cpu is not None else None
    memory = _validate_auto_percent("memory", raw_memory, notes) if raw_memory is not None else None
    disk = _validate_auto_percent("disk", raw_disk, notes) if raw_disk is not None else None

    if raw_disk is None:
        notes.append("disk percentage is unavailable in Kubernetes auto-metrics mode.")

    need_cpu = raw_cpu is None
    need_memory = raw_memory is None
    if not (need_cpu or need_memory):
        return cpu, memory, disk

    missing_names = [name for name, needed in (("cpu", need_cpu), ("memory", need_memory)) if needed]
    try:
        top_output = run(*base_cmd, "top", "pod", a.pod, "--containers")
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError):
        notes.append(f"kubectl top unavailable; {', '.join(missing_names)} set to None.")
        return cpu, memory, disk

    top_row = parse_top_pod_containers(top_output, a.pod, a.container)
    if top_row is None:
        notes.append(
            f"container '{a.container}' missing from kubectl top output; {', '.join(missing_names)} set to None."
        )
        return cpu, memory, disk

    limits = find_container_limits(pod, a.container)
    if limits is None:
        notes.append(
            f"resource limits missing for container '{a.container}'; {', '.join(missing_names)} set to None."
        )
        return cpu, memory, disk

    top_cpu, top_mem = top_row
    if need_cpu:
        cpu = compute_usage_percent(
            "cpu", top_cpu, limits.get("cpu"), parse_cpu_cores, a.container, notes
        )
    if need_memory:
        memory = compute_usage_percent(
            "memory", top_mem, limits.get("memory"), parse_memory_bytes, a.container, notes
        )
    return cpu, memory, disk


def _clean_notes(notes):
    cleaned = [clean(note) for note in notes]
    return [note for note in cleaned if note][:32]


def _collect_kubernetes(a):
    auto_metrics = bool(getattr(a, "auto_metrics", False))
    include_details = bool(getattr(a, "details", False))
    raw_cpu = getattr(a, "cpu", None)
    raw_memory = getattr(a, "memory", None)
    raw_disk = getattr(a, "disk", None)

    if not all([a.context, a.namespace, a.container]) or (
        not auto_metrics and None in [raw_cpu, raw_memory, raw_disk]
    ):
        raise SystemExit("Supply context, namespace, container and measured cpu, memory, disk percentages.")
    for value in [a.pod, a.namespace, a.container, a.context]:
        if not re.fullmatch(r"[a-zA-Z0-9][\w.-]*", value):
            raise SystemExit("Use simple lab resource names.")
    source = f"{a.namespace}/{a.pod}/{a.container}"
    if len(source) > MAX_SOURCE_LEN:
        raise SystemExit(f"Combined source length {len(source)} exceeds {MAX_SOURCE_LEN} characters.")

    if not auto_metrics:
        cpu = _validate_percent("cpu", raw_cpu)
        memory = _validate_percent("memory", raw_memory)
        disk = _validate_percent("disk", raw_disk)

    k = ["kubectl", "--context", a.context, "-n", a.namespace]
    pod = _load_json("pod", *k, "get", "pod", a.pod, "-o", "json")
    status = _find_container_status(pod, a.pod, a.container)
    restarts = _validate_restarts(status.get("restartCount"))
    metadata = pod.get("metadata")
    uid = metadata.get("uid") if isinstance(metadata, dict) else None
    if not isinstance(uid, str) or not uid.strip():
        raise SystemExit(f"Missing metadata.uid for pod '{a.pod}'.")
    events = _load_json(
        "events",
        *k,
        "get",
        "events",
        "--field-selector",
        "involvedObject.uid=" + uid,
        "-o",
        "json",
    )

    pod_status = pod.get("status")
    raw_phase = pod_status.get("phase") if isinstance(pod_status, dict) else None
    pod_phase = clean(raw_phase)[:64] if isinstance(raw_phase, str) and raw_phase.strip() else None

    messages = [
        str(detail["reason"])
        for state in ("state", "lastState")
        if isinstance(status.get(state), dict)
        for detail in status[state].values()
        if isinstance(detail, dict) and detail.get("reason")
    ]
    if auto_metrics and pod_phase:
        messages.append(f"phase={pod_phase}")

    items = events.get("items")
    if isinstance(items, list):
        messages += [
            str(e["message"])
            for e in items
            if isinstance(e, dict) and e.get("type") == "Warning" and e.get("message")
        ][-3:]

    if auto_metrics:
        current_logs = _fetch_logs(k, a.pod, a.container, previous=False)
        if current_logs:
            messages.append(current_logs)
        if restarts > 0:
            prev_logs = _fetch_logs(k, a.pod, a.container, previous=True)
            if prev_logs and prev_logs != current_logs:
                messages.append(prev_logs)
    else:
        log_text = _fetch_logs(k, a.pod, a.container, previous=(restarts > 0))
        if log_text:
            messages.append(log_text)

    notes = []
    if auto_metrics:
        cpu, memory, disk = _resolve_k8s_auto_metrics(a, k, pod, notes)

    snapshot = dict(
        source=source,
        message=clean("\n".join(messages)) or "no event",
        cpu=cpu,
        memory=memory,
        disk=disk,
        restarts=restarts,
    )
    if auto_metrics or include_details:
        details = {}
        if pod_phase:
            details["pod_phase"] = pod_phase
        cleaned_notes = _clean_notes(notes)
        if cleaned_notes:
            details["metric_notes"] = cleaned_notes
        if details:
            snapshot["details"] = details
    return snapshot


def _collect_linux(a):
    restarts = _validate_restarts(getattr(a, "restarts", 0))
    include_details = bool(getattr(a, "details", False))
    try:
        lines = run("journalctl", "--no-pager", "-o", "json", "-p", "warning", "-n", "8", "--since=-10min")
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise SystemExit("Failed to read system journal with journalctl.") from exc
    msgs = []
    for x in lines.splitlines():
        if x.startswith("{"):
            try:
                entry = json.loads(x)
            except json.JSONDecodeError:
                continue
            if isinstance(entry, dict) and entry.get("MESSAGE") is not None:
                msgs.append(str(entry["MESSAGE"]))

    disk_info = psutil.disk_usage("/")
    snapshot = dict(
        source="linux-host",
        message=clean("\n".join(reversed(msgs))) or "no recent warnings",
        cpu=_validate_percent("cpu", psutil.cpu_percent(1)),
        memory=_validate_percent("memory", psutil.virtual_memory().percent),
        disk=_validate_percent("disk", disk_info.percent),
        restarts=restarts,
    )
    if include_details:
        details = {}
        notes = []
        free_bytes = getattr(disk_info, "free", None)
        if not isinstance(free_bytes, bool) and isinstance(free_bytes, int) and free_bytes >= 0:
            details["disk_free_bytes"] = free_bytes
        else:
            notes.append("available disk bytes unavailable.")

        try:
            unit_out = run(
                "systemctl",
                "list-units",
                "--type=service",
                "--state=failed",
                "--no-legend",
                "--no-pager",
                "--plain",
            )
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError):
            notes.append("failed systemd services unavailable via systemctl.")
        else:
            details["failed_services"] = [
                cleaned for svc in parse_failed_services(unit_out) if (cleaned := clean(svc))
            ][:256]

        cleaned_notes = _clean_notes(notes)
        if cleaned_notes:
            details["metric_notes"] = cleaned_notes
        if details:
            snapshot["details"] = details
    return snapshot


def collect(a):
    if getattr(a, "pod", None):
        return _collect_kubernetes(a)
    return _collect_linux(a)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for field in ["pod", "container", "context", "namespace"]:
        parser.add_argument("--" + field)
    for field in ["cpu", "memory", "disk"]:
        parser.add_argument("--" + field, type=float)
    parser.add_argument("--restarts", type=int, default=0, help="Observed service restart count")
    parser.add_argument(
        "--auto-metrics",
        action="store_true",
        help="Compute Kubernetes CPU and memory percentages from kubectl top and container limits",
    )
    parser.add_argument(
        "--details",
        action="store_true",
        help="Include optional details (Linux free disk bytes and failed systemd services, or pod phase)",
    )
    parser.add_argument("--submit", action="store_true")
    args = parser.parse_args()
    snapshot = collect(args)
    print(json.dumps(snapshot, indent=2))
    if args.submit and input("Store this exact snapshot locally? [y/N] ").lower() == "y":
        response = httpx.post("http://127.0.0.1:8000/triage", json=snapshot, timeout=180)
        response.raise_for_status()
        print(response.json())
