"""Linux host CPU, memory, disk/inode, journald warning, and systemd service collector."""
from __future__ import annotations

import json
import os
import re
import subprocess
from typing import Any, Callable

import psutil

from masking import clean
from collectors.common import (
    run as default_run,
    validate_percent,
    validate_restarts,
)

_UNIT_NAME_RE = re.compile(r"[a-zA-Z0-9@_.:-]+")


def _validate_service_name(service: str) -> str:
    if not isinstance(service, str) or not _UNIT_NAME_RE.fullmatch(service):
        raise SystemExit("Invalid systemd service name.")
    return service


def _bytes_to_gib(value: Any) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0:
        return round(float(value) / (1024**3), 3)
    return None


def _collect_journal_warnings(
    runner: Callable[..., str],
    *,
    journal_lines: int,
    since: str,
    service: str | None,
    allow_missing: bool,
) -> tuple[list[dict[str, Any]], list[str], str | None]:
    cmd = ["journalctl", "--no-pager", "-o", "json", "-p", "warning", "-n", str(journal_lines), f"--since={since}"]
    if service:
        cmd.extend(["-u", service])
    try:
        raw = runner(*cmd)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, FileNotFoundError, OSError) as exc:
        if not allow_missing:
            raise SystemExit("Failed to read system journal with journalctl.") from exc
        return [], [], f"journalctl unavailable ({type(exc).__name__})"

    entries: list[dict[str, Any]] = []
    raw_messages: list[str] = []
    for line in raw.splitlines():
        if not line.startswith("{"):
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(obj, dict) or obj.get("MESSAGE") is None:
            continue
        msg_text = str(obj["MESSAGE"])
        raw_messages.append(msg_text)
        entries.append({
            "unit": obj.get("_SYSTEMD_UNIT") or obj.get("SYSLOG_IDENTIFIER"),
            "priority": obj.get("PRIORITY"),
            "timestamp_us": obj.get("__REALTIME_TIMESTAMP"),
            "message": clean(msg_text),
        })
    entries.reverse()
    raw_messages.reverse()
    return entries, raw_messages, None


def _parse_systemctl_failed_plain(raw: str) -> list[dict[str, Any]]:
    units: list[dict[str, Any]] = []
    for line in raw.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        # Handle optional leading status bullet '●'
        if stripped.startswith(("●", "*")):
            stripped = stripped[1:].strip()
        parts = stripped.split(None, 4)
        if len(parts) < 4:
            continue
        units.append({
            "unit": parts[0],
            "load": parts[1],
            "active": parts[2],
            "sub": parts[3],
            "description": clean(parts[4]) if len(parts) > 4 else "",
        })
    return units


def _collect_failed_services(
    runner: Callable[..., str],
    *,
    service: str | None = None,
) -> dict[str, Any]:
    failed_units: list[dict[str, Any]] = []
    status = "ok"
    error: str | None = None

    json_cmd = ("systemctl", "list-units", "--state=failed", "--no-pager", "--plain", "--no-legend", "--output=json")
    plain_cmd = ("systemctl", "list-units", "--state=failed", "--no-pager", "--plain", "--no-legend")

    try:
        raw_json = runner(*json_cmd)
        parsed = json.loads(raw_json) if raw_json else []
        if isinstance(parsed, list):
            for item in parsed:
                if not isinstance(item, dict):
                    continue
                failed_units.append({
                    "unit": item.get("unit"),
                    "load": item.get("load"),
                    "active": item.get("active"),
                    "sub": item.get("sub"),
                    "description": clean(str(item.get("description", ""))) if item.get("description") else "",
                })
        else:
            raise ValueError("Unexpected systemctl JSON format")
    except (subprocess.CalledProcessError, ValueError, json.JSONDecodeError):
        try:
            raw_plain = runner(*plain_cmd)
            failed_units = _parse_systemctl_failed_plain(raw_plain)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, FileNotFoundError, OSError) as exc:
            status = "unavailable"
            error = f"systemctl unavailable ({type(exc).__name__})"
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError) as exc:
        status = "unavailable"
        error = f"systemctl unavailable ({type(exc).__name__})"

    target_service: dict[str, Any] | None = None
    if service:
        try:
            show_raw = runner(
                "systemctl",
                "show",
                service,
                "--property=Id,ActiveState,SubState,Result,ExecMainStatus,NRestarts",
                "--no-pager",
            )
            props: dict[str, str] = {}
            for line in show_raw.splitlines():
                if "=" in line:
                    k, v = line.split("=", 1)
                    props[k.strip()] = v.strip()
            if props:
                n_restarts_raw = props.get("NRestarts")
                n_restarts = int(n_restarts_raw) if n_restarts_raw and n_restarts_raw.isdigit() else None
                target_service = {
                    "id": props.get("Id") or service,
                    "active_state": props.get("ActiveState"),
                    "sub_state": props.get("SubState"),
                    "result": props.get("Result"),
                    "exec_main_status": props.get("ExecMainStatus"),
                    "n_restarts": n_restarts,
                }
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, FileNotFoundError, OSError) as exc:
            target_service = {"id": service, "error": f"systemctl show failed ({type(exc).__name__})"}

    return {
        "status": status,
        "error": error,
        "failed_count": len(failed_units) if status == "ok" else None,
        "failed_units": failed_units,
        "target_service": target_service,
    }


def _collect_disk_details(psutil_mod: Any, disk_path: str) -> tuple[float | int, dict[str, Any]]:
    root_du = psutil_mod.disk_usage(disk_path)
    root_percent = validate_percent("disk", root_du.percent)
    free_bytes = getattr(root_du, "free", None)
    total_bytes = getattr(root_du, "total", None)
    used_bytes = getattr(root_du, "used", None)

    inodes: dict[str, Any] | None = None
    if hasattr(os, "statvfs"):
        try:
            st = os.statvfs(disk_path)
            if st.f_files > 0:
                inodes_used = st.f_files - st.f_favail
                inodes = {
                    "total": st.f_files,
                    "free": st.f_favail,
                    "used_percent": round((inodes_used / st.f_files) * 100.0, 2),
                }
        except OSError:
            inodes = None

    mounts: list[dict[str, Any]] = []
    if hasattr(psutil_mod, "disk_partitions"):
        try:
            for part in psutil_mod.disk_partitions(all=False):
                fstype = getattr(part, "fstype", "") or ""
                if fstype in {"squashfs", "tmpfs", "devtmpfs", "overlay"}:
                    continue
                try:
                    pdu = psutil_mod.disk_usage(part.mountpoint)
                except OSError:
                    continue
                mounts.append({
                    "device": getattr(part, "device", None),
                    "mountpoint": getattr(part, "mountpoint", None),
                    "fstype": fstype,
                    "percent": getattr(pdu, "percent", None),
                    "free_bytes": getattr(pdu, "free", None),
                    "free_gib": _bytes_to_gib(getattr(pdu, "free", None)),
                    "total_bytes": getattr(pdu, "total", None),
                })
        except OSError:
            mounts = []

    disk_details = {
        "path": disk_path,
        "percent": root_percent,
        "total_bytes": total_bytes,
        "used_bytes": used_bytes,
        "free_bytes": free_bytes,
        "free_gib": _bytes_to_gib(free_bytes),
        "inodes": inodes,
        "mounts": mounts,
    }
    return root_percent, disk_details


def collect_linux(
    *,
    restarts: int = 0,
    service: str | None = None,
    include_services: bool = True,
    disk_path: str = "/",
    journal_lines: int = 8,
    since: str = "-10min",
    allow_journal_missing: bool = False,
    runner: Callable[..., str] = default_run,
    psutil_mod: Any = psutil,
) -> dict[str, Any]:
    """Collect Linux CPU, memory, disk/available-space, journal warnings, and systemd service failures.

    Returns:
      - snapshot: 6-key dict compatible with api.Snapshot
      - snapshot_ready: True
      - details: extended Linux metrics kept separate from api.Snapshot
    """
    validated_restarts = validate_restarts(restarts)
    validated_service = _validate_service_name(service) if service else None

    journal_entries, journal_raw_msgs, journal_error = _collect_journal_warnings(
        runner,
        journal_lines=journal_lines,
        since=since,
        service=validated_service,
        allow_missing=allow_journal_missing,
    )

    services_info = (
        _collect_failed_services(runner, service=validated_service)
        if include_services
        else {"status": "skipped", "error": None, "failed_count": None, "failed_units": [], "target_service": None}
    )

    cpu_pct = validate_percent("cpu", psutil_mod.cpu_percent(1))
    vm = psutil_mod.virtual_memory()
    mem_pct = validate_percent("memory", vm.percent)
    disk_pct, disk_details = _collect_disk_details(psutil_mod, disk_path)

    cpu_count = psutil_mod.cpu_count(logical=True) if hasattr(psutil_mod, "cpu_count") else None
    cpu_times = None
    if hasattr(psutil_mod, "cpu_times_percent"):
        try:
            ct = psutil_mod.cpu_times_percent(interval=None)
            cpu_times = {
                k: getattr(ct, k)
                for k in ("user", "system", "idle", "iowait")
                if getattr(ct, k, None) is not None
            }
        except Exception:
            cpu_times = None

    load_avg: list[float] | None = None
    if hasattr(os, "getloadavg"):
        try:
            load_avg = [round(x, 2) for x in os.getloadavg()]
        except OSError:
            load_avg = None

    swap_details: dict[str, Any] | None = None
    if hasattr(psutil_mod, "swap_memory"):
        try:
            sw = psutil_mod.swap_memory()
            swap_details = {
                "percent": getattr(sw, "percent", None),
                "total_bytes": getattr(sw, "total", None),
                "used_bytes": getattr(sw, "used", None),
                "free_bytes": getattr(sw, "free", None),
            }
        except Exception:
            swap_details = None

    msg_parts = list(journal_raw_msgs)
    if include_services and services_info.get("failed_units"):
        failed_summary = ", ".join(
            f"failed unit {u.get('unit')} ({u.get('active')}/{u.get('sub')})"
            for u in services_info["failed_units"][:5]
            if u.get("unit")
        )
        if failed_summary:
            msg_parts.append(failed_summary)
    if services_info.get("target_service"):
        ts = services_info["target_service"]
        if ts.get("active_state") and ts["active_state"] != "active":
            msg_parts.append(
                f"service {ts.get('id')} state={ts.get('active_state')}/{ts.get('sub_state')} result={ts.get('result')}"
            )

    masked_message = clean("\n".join(msg_parts)) or "no recent warnings"

    snapshot = {
        "source": "linux-host",
        "message": masked_message,
        "cpu": cpu_pct,
        "memory": mem_pct,
        "disk": disk_pct,
        "restarts": validated_restarts,
    }

    details = {
        "collector": "linux",
        "cpu": {
            "percent": cpu_pct,
            "logical_cores": cpu_count,
            "times_percent": cpu_times,
            "load_average": load_avg,
        },
        "memory": {
            "percent": mem_pct,
            "total_bytes": getattr(vm, "total", None),
            "available_bytes": getattr(vm, "available", None),
            "available_gib": _bytes_to_gib(getattr(vm, "available", None)),
            "used_bytes": getattr(vm, "used", None),
            "swap": swap_details,
        },
        "disk": disk_details,
        "journal": {
            "status": "unavailable" if journal_error else "ok",
            "error": journal_error,
            "warning_count": len(journal_entries),
            "warnings": journal_entries,
        },
        "services": services_info,
        "masked_message": masked_message,
    }

    return {
        "snapshot": snapshot,
        "snapshot_ready": True,
        "snapshot_blockers": [],
        "details": details,
    }
