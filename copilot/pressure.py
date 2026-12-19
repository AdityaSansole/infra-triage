"""Small logistic model fitted offline by evaluation.train_pressure."""
from math import log
from datetime import datetime
from triage.live import LIMITS

COEFFICIENTS = (0.717759, 0.034862, 0.586076, 0.604635, 0.106169)
INTERCEPT = -0.499847


def features(history):
    values = [row["memory"] - LIMITS["memory"] for row in history[-12:]]
    return [values[-1], values[-1] - values[-2], sum(x >= 0 for x in values)/12,
            sum(values[-4:])/4, max(values) - min(values)]


def predicted(history):
    if len(history) < 24 or not LIMITS["memory"] - 2 <= history[-1]["memory"] < LIMITS["memory"]:
        return False
    times = [datetime.fromisoformat(row["time"]) for row in history[-24:]]
    if any(not 0 < (b-a).total_seconds() <= 12 for a, b in zip(times, times[1:])):
        return False
    score = INTERCEPT + sum(a*b for a, b in zip(COEFFICIENTS, features(history)))
    return score >= log(0.4 / 0.6)
