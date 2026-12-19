"""Shared validation, subprocess execution, and Kubernetes unit-conversion helpers."""
from __future__ import annotations

import math
import re
import subprocess
from typing import Any

MAX_RESTARTS = 1_000_000
MAX_SOURCE_LEN = 120

_K8S_NAME_RE = re.compile(r"[a-zA-Z0-9][\w.-]*")

_CPU_SUFFIX_MULTIPLIERS = {
    "n": 1e-6,   # nanocores -> millicores
    "u": 1e-3,   # microcores -> millicores
    "m": 1.0,    # millicores -> millicores
    "": 1000.0,  # cores -> millicores
}

_BYTE_SUFFIX_MULTIPLIERS = {
    "": 1,
    "Ki": 1024,
    "Mi": 1024**2,
    "Gi": 1024**3,
    "Ti": 1024**4,
    "Pi": 1024**5,
    "Ei": 1024**6,
    "k": 1000,
    "K": 1000,
    "M": 1000**2,
    "G": 1000**3,
    "T": 1000**4,
    "P": 1000**5,
    "E": 1000**6,
}

_QUANTITY_RE = re.compile(r"^\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)\s*([a-zA-Z]*)\s*$")


def run(*args: str, timeout: int = 20) -> str:
    """Execute a local CLI command and return stripped stdout."""
    return subprocess.check_output(args, text=True, timeout=timeout).strip()


def validate_k8s_name(value: Any, label: str = "resource") -> str:
    """Validate simple Kubernetes identifier names before invoking kubectl."""
    if not isinstance(value, str) or not _K8S_NAME_RE.fullmatch(value):
        raise SystemExit(f"Use simple lab resource names (invalid {label}).")
    return value


def validate_percent(name: str, value: Any) -> float | int:
    """Validate that a metric is a finite percentage in [0, 100]."""
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or not 0 <= value <= 100
    ):
        raise SystemExit(f"{name} must be a percentage between 0 and 100.")
    return value


def validate_restarts(value: Any) -> int:
    """Validate that restart count is an integer within API bounds."""
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MAX_RESTARTS:
        raise SystemExit(f"restarts must be an integer between 0 and {MAX_RESTARTS}.")
    return value


def _split_quantity(raw: Any) -> tuple[float, str]:
    if isinstance(raw, bool) or raw is None:
        raise ValueError(f"Invalid resource quantity: {raw!r}")
    text = str(raw).strip()
    if not text:
        raise ValueError("Empty resource quantity")
    match = _QUANTITY_RE.fullmatch(text)
    if not match:
        raise ValueError(f"Malformed resource quantity: {raw!r}")
    number = float(match.group(1))
    suffix = match.group(2)
    if not math.isfinite(number) or number < 0:
        raise ValueError(f"Non-finite or negative resource quantity: {raw!r}")
    return number, suffix


def parse_cpu_millicores(raw: Any) -> float:
    """Convert a Kubernetes CPU quantity (e.g. '250m', '500000000n', '0.5') to millicores."""
    number, suffix = _split_quantity(raw)
    if suffix not in _CPU_SUFFIX_MULTIPLIERS:
        raise ValueError(f"Unsupported CPU unit suffix {suffix!r} in {raw!r}")
    return number * _CPU_SUFFIX_MULTIPLIERS[suffix]


def parse_bytes(raw: Any) -> float:
    """Convert a Kubernetes memory or storage quantity (e.g. '128Mi', '1G') to bytes."""
    number, suffix = _split_quantity(raw)
    if suffix not in _BYTE_SUFFIX_MULTIPLIERS:
        raise ValueError(f"Unsupported byte unit suffix {suffix!r} in {raw!r}")
    return number * _BYTE_SUFFIX_MULTIPLIERS[suffix]


def calculate_percentage(usage: float | None, limit: float | None) -> float | None:
    """Compute percentage (usage / limit) * 100 without clipping or fabricating absent values."""
    if usage is None or limit is None:
        return None
    if not math.isfinite(usage) or not math.isfinite(limit) or limit <= 0 or usage < 0:
        return None
    percentage = (usage / limit) * 100.0
    # Reserve rounding for valid observations so slight overruns stay detectable.
    return percentage if usage > limit else round(percentage, 2)
