from datetime import datetime

import httpx
import numpy as np
from scipy.stats import theilslopes

from triage.live import LIMITS, answer


def projections(history):
    """Keep only rising trends that beat a constant forecast on recent samples."""
    rows = history[-60:]
    if len(rows) < 24:
        return []
    t = np.array([datetime.fromisoformat(r["time"]).timestamp() for r in rows])
    t -= t[0]
    if min(np.diff(t)) <= 0 or max(np.diff(t)) > 12:
        return []
    warnings = []
    for key, limit in LIMITS.items():
        y = np.array([r[key] for r in rows])
        slope, offset, low, _ = theilslopes(y[:-6], t[:-6])
        error = np.mean(abs(y[-6:] - (offset + slope * t[-6:])))
        baseline = np.mean(abs(y[-6:] - y[-7]))
        if low <= 0 or error >= baseline or y[-1] >= limit:
            continue
        fit = theilslopes(y, t)
        if fit.low_slope > 0:
            eta = (limit - y[-1]) / fit.slope
            if 0 < eta <= min(300, t[-1]):
                warnings.append((key, max(1, round(eta))))
    return warnings


def forecast(history):
    return [f"{key.upper()} may reach {LIMITS[key]}% in about {eta}s if this trend continues."
            for key, eta in projections(history)]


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
