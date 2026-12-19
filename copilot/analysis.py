import os
from datetime import datetime
from functools import lru_cache
from threading import Lock

import httpx
import numpy as np
from scipy.stats import theilslopes

from triage.live import LIMITS, answer
from copilot.pressure import predicted


def recent_eta(t, y, limit):
    """Validate a short local trend on two unseen readings before extrapolating."""
    t, y = t[-6:], y[-6:]
    if y[-1] >= limit or np.any(np.diff(y[-4:]) <= 0):
        return None
    rates = np.diff(y) / np.diff(t)
    rate = np.median(rates[:3])
    if rate <= 0:
        return None
    predicted = y[-3] + rate * (t[-2:] - t[-3])
    if np.mean(abs(predicted - y[-2:])) >= np.mean(abs(y[-2:] - y[-3])):
        return None
    eta = (limit - y[-1]) / np.median(rates[-3:])
    if 0 < eta <= 10:
        return max(1, round(eta))
    return None


def projections(history, *, short=True):
    """Keep only rising trends that beat a constant forecast on recent samples."""
    rows = history[-60:]
    if len(rows) < 24:
        return []
    t = np.array([datetime.fromisoformat(r["time"]).timestamp() for r in rows])
    gaps = np.flatnonzero((np.diff(t) <= 0) | (np.diff(t) > 12))
    if gaps.size:
        offset = gaps[-1] + 1
        t, rows = t[offset:], rows[offset:]
        if len(rows) < 24:
            return []
    t -= t[0]
    warnings = []
    for key, limit in LIMITS.items():
        y = np.array([r[key] for r in rows])
        if y[-1] >= limit:
            continue
        if short:
            eta = recent_eta(t, y, limit)
            if eta is not None:
                warnings.append((key, eta))
                continue
        slope, offset, low, _ = theilslopes(y[:-6], t[:-6])
        error = np.mean(abs(y[-6:] - (offset + slope * t[-6:])))
        baseline = np.mean(abs(y[-6:] - y[-7]))
        if low <= 0 or error >= baseline:
            continue
        fit = theilslopes(y, t)
        if fit.low_slope > 0:
            eta = (limit - y[-1]) / fit.slope
            if 0 < eta <= min(300, t[-1]):
                warnings.append((key, max(1, round(eta))))
    return warnings


def memory_rebound(history):
    """Forecast a return to high RAM on the next poll after recent pressure."""
    if len(history) < 24:
        return 0
    limit = LIMITS["memory"]
    if not limit - 1 <= history[-1]["memory"] < limit:
        return 0
    times = [datetime.fromisoformat(r["time"]) for r in history[-24:]]
    if any(not 0 < (b - a).total_seconds() <= 12 for a, b in zip(times, times[1:])):
        return 0
    count = sum(row["memory"] >= limit for row in history[-13:-1])
    return count if count >= 5 else 0


_forecast_lock = Lock()


@lru_cache(maxsize=2)
def _forecast(samples, sensitive=False):
    history = [dict(zip(("time", *LIMITS), sample)) for sample in samples]
    count = 0 if sensitive else memory_rebound(history)
    alerts = []
    if count:
        alerts.append(f"Memory may return to {LIMITS['memory']}% on the next reading. "
                      f"It reached that level in {count} of the previous 12 readings. "
                      "Check the largest apps.")
    elif sensitive and predicted(history):
        alerts.append("Memory may reach 90% on the next reading based on recent usage. Check the largest apps.")
    memory_warning = bool(alerts)
    for key, eta in projections(history):
        if key != "memory" or not memory_warning:
            alerts.append(f"{key.upper()} may reach {LIMITS[key]}% in about {eta}s if this trend continues.")
    return tuple(alerts)


def forecast(history):
    # The dashboard, widget and IDE poll independently. Cache only numeric data and time.
    samples = tuple((r["time"], *(r[key] for key in LIMITS)) for r in history[-60:])
    with _forecast_lock:
        return list(_forecast(samples, os.getenv("TRIAGE_SENSITIVE_FORECAST") == "1"))


def investigate(monitor, question, uid=None, generate=False):
    history, events, active = monitor.snapshot()
    if uid is None:
        return {"answer": answer(question, history, events, active)}
    item = next((i for i in monitor.incident_list() if i["id"] == uid), None)
    if not item:
        raise LookupError
    evidence = list(item["timeline"])[-5:]
    result = {"answer": f"{item['status']} | {item['count']} report(s). {item['tip']}",
              "evidence": evidence}
    if any(w in question.lower() for w in ("when", "time", "last")):
        result["answer"] = "Last update " + item["last"]
    doc = dict(id="host." + item["kind"], context=item["title"], check=item["tip"])
    result.update(check=item["tip"], source=doc["id"] + " (local incident timeline)")
    if generate:
        from triage.engine import draft
        try:
            result["hypothesis"] = draft(dict(question=question, observations=evidence), doc)["diagnosis"]
        except (httpx.HTTPError, ValueError):
            result["hypothesis"] = "No validated local model response. See the recorded evidence."
    return result
