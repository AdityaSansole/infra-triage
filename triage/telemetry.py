"""Prepare scoped evidence for the sidebar without forwarding the entire status response."""
from functools import lru_cache
import re
import time

from triage.live import LIMITS, LABELS, TIPS


@lru_cache(maxsize=1)
def host_index():
    from triage.engine import Search
    topics = {
        "cpu": ("High CPU utilization can reflect processor demand from a busy app. A short spike can be normal.", "cpu"),
        "memory": ("RAM usage measures memory pressure. Compare available memory and application usage over time.", "memory"),
        "disk": ("Disk usage describes filesystem space. High usage alone does not establish slow disk I/O.", "disks"),
        "failure": ("A reported crash or service failure may coincide with resource pressure. Timing alone cannot establish a cause.", "processes"),
    }
    return Search(docs=[dict(id="host." + key, context=text, check=TIPS[key],
                             url="https://psutil.readthedocs.io/en/latest/#" + anchor)
                        for key, (text, anchor) in topics.items()])


def monitor_data(monitor):
    with monitor.lock:
        history, events, active = monitor.snapshot()
        fresh = history and not monitor.error and time.monotonic() - monitor.last <= 15
        return dict(reading=history[-1] if fresh else None, events=events, active=active)


def live_reply(question, data, target, generate):
    from triage.assistant import respond, explain
    from triage.masking import clean
    question = clean(question)
    r = data.get("reading")
    unavailable = {"answer": "No fresh readings for this target. Check the connection and try again."}
    details = []
    if target != "This computer":
        source = data.get("sources", {}).get(target, {})
        if not source.get("items"):
            return unavailable
        rows = source["items"]
        if target.startswith("Linux / "):
            r = dict(time=source["time"], **{k: row["percent"] for k, row in zip(LIMITS, rows[:3])})
            details.append("Services: " + rows[-1]["state"])
        else:
            issues = [row for row in rows if row["issue"]]
            if not issues:
                return {"answer": f"No flagged workloads among {len(rows)} observed at {source['time']}."}
            row = next((i for i in issues if i["name"].lower() in question.lower()), issues[0])
            evidence = clean(f"{source['time']} | {row['name']} | {row['state']}")
            result = respond(question, row["state"], generate=generate)
            if "source" not in result:
                result["answer"] = row["issue"]
            return dict(result, evidence=evidence)
    if not r:
        return unavailable
    key = next((k for k, pattern in (("cpu", r"\b(cpu|processor)\b"), ("disk", r"\b(disk|storage|space)\b"),
                                     ("memory", r"\b(memory|ram)\b")) if re.search(pattern, question, re.I)), None)
    if key is None:
        key = max(LIMITS, key=lambda k: r[k] / LIMITS[k])
    summary = " | ".join(f"{LABELS[k]} {r[k]}%" for k in LIMITS)
    if target == "This computer":
        for field, unit in (("cpu", "%"), ("memory", " MiB")):
            apps = r.get("top", {}).get(field, [])
            if apps:
                details.append(f"Top {field}: {apps[0]['name']} ({apps[0][field]}{unit})")
        failures = [e for e in data.get("events", []) if e["kind"] == "failure"]
        if failures:
            details.append("Last failure: " + failures[0]["time"] + " " + failures[0]["message"])
    evidence = clean(" | ".join([r["time"], summary, *details]))
    above = [LABELS[k] for k in LIMITS if r[k] >= LIMITS[k]]
    finding = (", ".join(above) + " at or above threshold." if above else
               "No sampled metric is above its threshold. This snapshot cannot rule out short spikes.")
    topic = {"cpu": "CPU utilization", "memory": "RAM memory", "disk": "disk usage"}[key]
    if re.search(r"\b(crash|failed|failure|crashed)\b", question, re.I):
        topic = "crash service failure"
    doc, _ = host_index().rank(topic + " " + question)[0]
    result = explain(question, evidence, dict(doc, context=finding + " " + doc["context"]),
                     "Host metrics / TF-IDF", generate)
    return dict(result, evidence=evidence)
