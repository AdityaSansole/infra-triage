"""Session incident lifecycle. The owning Monitor serializes changes under its lock."""
from collections import deque
from copy import deepcopy

import pandas as pd


def correlate(records, history):
    """Attach the latest preceding host sample, never a reading after the failure."""
    if not history or not records:
        return {}
    samples = pd.DataFrame(history)[["time", "cpu", "memory", "disk"]].copy()
    events = pd.DataFrame(records, columns=["id", "time", "name", "action"])
    for frame in (samples, events):
        frame["at"] = pd.to_datetime(frame.time, format="mixed", utc=True, errors="coerce").dt.as_unit("ns")
        frame.dropna(subset=["at"], inplace=True)
        # Keep both merge keys and tolerance in nanoseconds, including fractional timestamps.
        frame["at"] = frame["at"].astype("int64")
    pairs = pd.merge_asof(events.sort_values("at"), samples.sort_values("at"),
                          on="at", direction="backward", tolerance=pd.Timedelta(seconds=30).value)
    return {row.id: f"{row.time_y} | CPU {row.cpu:g}% | Memory {row.memory:g}% | Disk {row.disk:g}%"
            for row in pairs.dropna(subset=["time_y"]).itertuples()}


class IncidentBook:
    def __init__(self):
        self.items = {}
        self.serial = 0

    def report(self, key, event, context=None):
        item = self.items.get(key)
        if item is None:
            if len(self.items) >= 100:
                # Prefer evicting resolved records, then the oldest application failure.
                eligible = [k for k in self.items if k[0] == "failure" or
                            self.items[k]["status"] == "Resolved"]
                victim = min(eligible, key=lambda k: (self.items[k]["status"] != "Resolved",
                                                       self.items[k]["last"]))
                del self.items[victim]
            self.serial += 1
            item = self.items[key] = dict(id=self.serial, kind=event["kind"], title=event["message"],
                                           count=0, status="Open", timeline=deque(maxlen=20))
        if item["status"] == "Resolved":
            item["status"] = "Open"
            item["timeline"].append((event["time"], "Reopened after another report."))
        item["count"] += 1
        item["last"] = event["time"]
        item["tip"] = event["tip"]
        item["timeline"].append((event["time"], event["message"]))
        if event["kind"] == "failure":
            item["timeline"].append((event["time"], context or "No preceding sample within 30 seconds."))

    def recover(self, kind, when, message):
        item = self.items.get((kind,))
        if item:
            item.update(status="Resolved", last=when)
            item["timeline"].append((when, message))

    def update(self, uid, action, now):
        item = next((v for v in self.items.values() if v["id"] == uid), None)
        if not item or item["status"] == "Resolved":
            return False
        if action == "Investigating" and item["status"] == "Open":
            message = "Investigation started."
        elif action == "Resolved" and item["kind"] == "failure":
            message = "User confirmed recovery."
        else:
            return False
        item.update(status=action, last=now)
        item["timeline"].append((now, message))
        return True

    def snapshot(self):
        items = sorted(self.items.values(), key=lambda v: v["last"], reverse=True)
        return deepcopy(items)
