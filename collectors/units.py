"""Pure unit, limit, and command-output parsers for resource collection."""
from decimal import Decimal, InvalidOperation
import math
import re

_QUANTITY_RE = re.compile(
    r"^\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)\s*([a-zA-Z]*)\s*$"
)

_CPU_FACTORS = {
    "": Decimal("1"),
    "m": Decimal("1e-3"),
    "u": Decimal("1e-6"),
    "n": Decimal("1e-9"),
}

_MEMORY_FACTORS = {
    "": Decimal(1),
    "B": Decimal(1),
    "Ki": Decimal(1024),
    "KiB": Decimal(1024),
    "Mi": Decimal(1024**2),
    "MiB": Decimal(1024**2),
    "Gi": Decimal(1024**3),
    "GiB": Decimal(1024**3),
    "Ti": Decimal(1024**4),
    "TiB": Decimal(1024**4),
    "Pi": Decimal(1024**5),
    "PiB": Decimal(1024**5),
    "Ei": Decimal(1024**6),
    "EiB": Decimal(1024**6),
    "k": Decimal(1000),
    "K": Decimal(1000),
    "kB": Decimal(1000),
    "KB": Decimal(1000),
    "M": Decimal(1000**2),
    "MB": Decimal(1000**2),
    "G": Decimal(1000**3),
    "GB": Decimal(1000**3),
    "T": Decimal(1000**4),
    "TB": Decimal(1000**4),
    "P": Decimal(1000**5),
    "PB": Decimal(1000**5),
    "E": Decimal(1000**6),
    "EB": Decimal(1000**6),
}


def _parse_quantity(value, factors):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        if not math.isfinite(value) or value < 0:
            return None
        return Decimal(str(value))
    if not isinstance(value, str):
        return None
    match = _QUANTITY_RE.match(value)
    if not match:
        return None
    num_text, unit = match.groups()
    factor = factors.get(unit)
    if factor is None:
        return None
    try:
        amount = Decimal(num_text)
    except InvalidOperation:
        return None
    if not amount.is_finite() or amount < 0:
        return None
    return amount * factor


def parse_cpu_cores(value):
    """Parse a Kubernetes CPU quantity into non-negative cores as Decimal, or None."""
    return _parse_quantity(value, _CPU_FACTORS)


def parse_memory_bytes(value):
    """Parse a Kubernetes memory quantity into non-negative bytes as Decimal, or None."""
    return _parse_quantity(value, _MEMORY_FACTORS)


def parse_top_pod_containers(output, pod_name, container_name):
    """Extract (cpu_str, memory_str) for pod/container from `kubectl top pod --containers`."""
    if not isinstance(output, str):
        return None
    has_pod_col = True
    for raw in output.splitlines():
        line = raw.strip()
        if not line:
            continue
        parts = line.split()
        first_upper = parts[0].upper()
        if first_upper == "POD":
            has_pod_col = True
            continue
        if first_upper in ("NAME", "CONTAINER"):
            has_pod_col = False
            continue
        if has_pod_col and len(parts) >= 4 and parts[0] == pod_name and parts[1] == container_name:
            return parts[2], parts[3]
        if not has_pod_col and len(parts) >= 3 and parts[0] == container_name:
            return parts[1], parts[2]
    return None


def find_container_limits(pod, container_name):
    """Return the container's resource limits dict from pod.spec.containers, or None."""
    spec = pod.get("spec")
    containers = spec.get("containers") if isinstance(spec, dict) else None
    if not isinstance(containers, list):
        return None
    container = next(
        (c for c in containers if isinstance(c, dict) and c.get("name") == container_name),
        None,
    )
    if container is None:
        return None
    resources = container.get("resources")
    limits = resources.get("limits") if isinstance(resources, dict) else None
    return limits if isinstance(limits, dict) else None


def compute_usage_percent(metric_name, usage_raw, limit_raw, parser, container_name, notes):
    """Compute 0..100 usage percentage without clamping or inventing missing values."""
    usage = parser(usage_raw)
    if usage is None:
        notes.append(f"{metric_name} usage unavailable or invalid for container '{container_name}'.")
        return None
    limit = parser(limit_raw)
    if limit is None or limit <= 0:
        notes.append(f"{metric_name} limit missing or non-positive for container '{container_name}'.")
        return None
    pct = (usage / limit) * Decimal(100)
    if not pct.is_finite() or pct < 0 or pct > 100:
        notes.append(
            f"{metric_name} usage ({round(float(pct), 2)}%) is outside 0..100 for container '{container_name}'."
        )
        return None
    return round(float(pct), 2)


def parse_failed_services(output):
    """Parse failed systemd service unit names from `systemctl list-units` output."""
    if not isinstance(output, str):
        return []
    services = []
    seen = set()
    for raw in output.splitlines():
        line = raw.strip()
        if not line:
            continue
        lower = line.lower()
        if lower.startswith("unit ") or lower.endswith("loaded units listed.") or lower.startswith("legend:"):
            continue
        parts = line.split()
        if parts[0] in {"●", "*"}:
            parts = parts[1:]
        if not parts:
            continue
        unit = parts[0]
        if unit not in seen:
            seen.add(unit)
            services.append(unit)
    return services
