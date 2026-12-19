"""Read a fixed Linux agent over a trusted SSH alias."""
import json
import re
import subprocess

from triage.live import LIMITS, LABELS


def alias(value):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,99}", value):
        raise ValueError("Use a configured SSH alias")
    return value


def linux_rows(name):
    result = subprocess.run(["ssh", "-T", "-oBatchMode=yes", "-oStrictHostKeyChecking=yes",
                             "-oConnectTimeout=5", "-oForwardAgent=no", "-oClearAllForwardings=yes",
                             alias(name), "python3 ~/.local/bin/infra_probe.py"],
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                            stdin=subprocess.DEVNULL, capture_output=True, timeout=10, check=True)
    data = json.loads(result.stdout)
    rows = []
    for key, limit in LIMITS.items():
        value = data[key]
        if type(value) not in (int, float) or not 0 <= value <= 100:
            raise ValueError("Invalid resource reading")
        high = value >= limit
        rows.append(dict(name=LABELS[key], state="High" if high else "Normal", percent=value,
                         issue="Inspect resource use on the remote server." if high else "",
                         healthy=not high))
    failed = data["failed"]
    if failed is not None and (type(failed) is not int or failed < 0):
        raise ValueError("Invalid failed service count")
    rows.append(dict(name="Services", state="Unavailable" if failed is None else f"{failed} failed",
                     issue="Review systemctl --failed on the remote server." if failed else "",
                     healthy=failed == 0))
    return rows
