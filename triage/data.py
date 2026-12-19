"""Training and test wording are deliberately disjoint. One row = one snapshot."""
import numpy as np
import pandas as pd

# Two training messages, then two held-out messages per class.
TEXT = {
    "normal": ["health check passed", "request completed successfully", "probe succeeded", "background job completed"],
    "crash": ["CrashLoopBackOff startup failure", "back-off restarting failed container", "container restarting after exit 1", "startup probe failed repeatedly"],
    "image": ["ImagePullBackOff registry unavailable", "failed to pull image", "ErrImagePull manifest unknown", "registry rejected image download"],
    "memory": ["OOMKilled memory limit", "out of memory killed process", "container terminated OOMKilled", "allocation failed under memory pressure"],
    "cpu": ["high cpu utilization", "cpu quota throttled", "processor saturation", "cpu time exhausted"],
    "disk": ["no space left on device", "ENOSPC write failed", "filesystem full", "write error no space left"],
    "permission": ["permission denied opening file", "access denied by policy", "EACCES permission denied", "avc denied read"],
    "network": ["service connection refused", "upstream timeout", "connection timed out", "no ready service endpoints"],
}
METRICS = ["cpu", "memory", "disk", "restarts"]


def samples(test=False, n=60):
    rng = np.random.default_rng(95 if test else 42)
    rows = []
    for label, messages in TEXT.items():
        for i in range(n):
            cpu, mem, disk = rng.uniform([5, 15, 20], [85, 85, 88])
            if label == "memory":
                mem = rng.uniform(76, 100)
            if label == "cpu":
                cpu = rng.uniform(80, 100)
            if label == "disk":
                disk = rng.uniform(85, 100)
            restarts = rng.integers(1, 8) if label in ("memory", "crash") else 0
            rows.append([messages[2 * int(test) + i % 2], cpu, mem, disk, restarts, label])
    return pd.DataFrame(rows, columns=["message", *METRICS, "label"])
