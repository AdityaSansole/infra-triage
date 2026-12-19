"""Classify recent log lines locally. Never forward the original text."""
import re

RULES = {
    "disk full": (r"no space left on device|disk full", "Check free space and inodes on the affected mount."),
    "access denied": (r"permission denied|access denied", "Check service identity and file permissions."),
    "memory pressure": (r"out of memory|oomkilled", "Compare memory usage with the container limit."),
    "connectivity": (r"connection refused|connection timed out", "Check service endpoints and listening ports."),
    "error": (r"\b(error|exception|fatal|panic)\b", "Review recent errors in the application log."),
    "warning": (r"\bwarn(ing)?\b", "Check for repeated warnings and changes in latency."),
}


def annotate(row, read):
    try:
        raw = read()
        if isinstance(raw, bytes):
            raw = raw.decode(errors="replace")
        if not isinstance(raw, str):
            raise ValueError
    except Exception:
        row["logs"] = "Unavailable"
        row["healthy"] = False
        return
    lines = raw[-65536:].splitlines()[-100:]
    hits = {}
    for line in lines:
        for name, (pattern, _) in RULES.items():
            if re.search(pattern, line, re.I):
                hits[name] = hits.get(name, 0) + 1
                break
    labels = [name for name in RULES if name in hits]
    row["logs"] = ", ".join(f"{name}: {hits[name]}" for name in labels) or "No matches"
    if labels:
        row["state"] += " | " + ", ".join(labels)
        row["healthy"] = False
        row["issue"] = row["issue"] or RULES[labels[0]][1]
