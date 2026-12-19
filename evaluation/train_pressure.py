"""Train only on development traces. Each feature precedes its target."""
import json
from pathlib import Path

from sklearn.linear_model import LogisticRegression

from triage.live import LIMITS


from copilot.pressure import features


def train(paths):
    x, y = [], []
    for path in paths:
        rows = [json.loads(line) for line in Path(path).read_text().splitlines()]
        for i in range(24, len(rows)):
            if LIMITS["memory"] - 2 <= rows[i-1]["memory"] < LIMITS["memory"]:
                x.append(features(rows[i-12:i]))
                y.append(int(rows[i]["memory"] >= LIMITS["memory"]))
    model = LogisticRegression(C=1.0).fit(x, y)
    return {"coefficients":model.coef_[0].round(6).tolist(), "intercept":round(float(model.intercept_[0]),6),
            "samples":len(y), "positives":sum(y)}


if __name__ == "__main__":
    import sys
    print(json.dumps(train(sys.argv[1:])))
