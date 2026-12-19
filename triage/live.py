"""Read-only host sampling. No command lines, user names or raw logs leave this module."""
from collections import deque
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import threading
import time
import xml.etree.ElementTree as ET

import psutil

from triage.incidents import IncidentBook, correlate

LIMITS = {"cpu": 90, "memory": 90, "disk": 95}
LABELS = {"cpu": "CPU", "memory": "Memory", "disk": "System disk"}
TIPS = {
    "cpu": "Check the busiest apps. Compare their CPU use with work you intentionally started.",
    "memory": "Check the largest apps below. Save your work and close unused apps if the pressure continues.",
    "disk": "Review large files on the system drive and confirm backups before removing anything.",
    "failure": "Check the application's own log at this time. Compare recent updates and repeat failures before deciding on a cause.",
}


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def safe_name(value):
    name = re.split(r"[/\\]", str(value or ""))[-1]
    return re.sub(r"[^\w .()+@-]", "", name)[:70] or "Unknown application"


class Sampler:
    def __init__(self):
        self.previous = {}
        self.last = None
        self.drive = Path.home().anchor or os.sep
        self.cores = psutil.cpu_count() or 1

    def sample(self):
        now = time.monotonic()
        cpu = psutil.cpu_percent(interval=0.25 if self.last is None else None)
        memory = psutil.virtual_memory()
        disk = psutil.disk_usage(self.drive)
        apps, current = {}, {}
        for proc in psutil.process_iter():
            if proc.pid == 0:
                continue
            try:
                with proc.oneshot():
                    key = (proc.pid, proc.create_time())
                    name = safe_name(proc.name())
                    rss = proc.memory_info().rss
                    times = proc.cpu_times()
            except (psutil.Error, OSError):
                continue
            current[key] = times.user + times.system
            item = apps.setdefault(name, {"name": name, "cpu": None, "memory": 0})
            item["memory"] += rss
            if key in self.previous and self.last is not None and now > self.last:
                delta = max(0, current[key] - self.previous[key])
                item["cpu"] = (item["cpu"] or 0) + delta * 100 / ((now - self.last) * self.cores)
        self.previous, self.last = current, now
        for item in apps.values():
            item["memory"] = round(item["memory"] / 1048576, 1)
            if item["cpu"] is not None:
                item["cpu"] = round(item["cpu"], 1)
        top = {}
        for field in ("cpu", "memory"):
            measured = [a for a in apps.values() if a[field] is not None]
            top[field] = sorted(measured, key=lambda a: a[field], reverse=True)[:5]
        return dict(time=stamp(), cpu=cpu, memory=memory.percent, disk=disk.percent,
                    free_gib=round(disk.free / 1073741824, 1), top=top)


def read_failures(system):
    if system == "Windows":
        command = ["wevtutil.exe", "qe", "Application",
                   "/q:*[System[(EventID=1000 or EventID=1002) and TimeCreated[timediff(@SystemTime) <= 120000]]]",
                   "/rd:true", "/c:40", "/f:xml", "/e:Events"]
    elif system == "Linux":
        command = ["journalctl", "--no-pager", "--since=-2min", "-n", "40", "-o", "json",
                   "SYSLOG_IDENTIFIER=systemd-coredump", "+", "MESSAGE_ID=be02cf6855d2428ba40df7e9d022f03d"]
    else:
        raise OSError("Unsupported event source")
    raw = subprocess.run(command, capture_output=True, check=True, timeout=5,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    return parse_failures(system, raw)


def parse_failures(system, raw):
    if system == "Windows":
        for event in ET.fromstring(raw).findall(".//{*}Event"):
            provider = event.find("./{*}System/{*}Provider").get("Name")
            if provider not in ("Application Error", "Application Hang"):
                continue
            fields = event.findall("./{*}EventData/{*}Data")
            name = next((f.text for f in fields if f.get("Name") == "AppName"),
                        fields[0].text if fields else None)
            when = event.find("./{*}System/{*}TimeCreated").get("SystemTime")
            identity = event.findtext("./{*}System/{*}EventRecordID")
            yield identity, when, safe_name(name), "stopped responding" if provider == "Application Hang" else "crashed"
    else:
        for line in raw.splitlines():
            row = json.loads(line)
            when = datetime.fromtimestamp(int(row["__REALTIME_TIMESTAMP"]) / 1e6, timezone.utc)
            name = row.get("COREDUMP_COMM") or row.get("UNIT")
            yield row["__CURSOR"], when.isoformat(), safe_name(name), "failed"


class Monitor:
    def __init__(self):
        self.system = platform.system()
        self.lock = threading.RLock()
        self.stop = threading.Event()
        self.history = deque(maxlen=180)
        self.incidents = IncidentBook()
        self.events = deque(maxlen=100)
        self.seen = deque(maxlen=300)
        self.pending, self.active = {}, {}
        self.failure_status = "Checking event source"
        self.error = None
        self.thread = threading.Thread(target=self.run, daemon=True, name="local-monitor")

    def record(self, sample, now):
        with self.lock:
            if self.history and now - self.last > 12:
                self.pending.clear()
            self.last = now
            self.history.append(sample)
            for key, limit in LIMITS.items():
                value = sample[key]
                if value >= limit:
                    start = self.pending.setdefault(key, now)
                    if now - start >= 30 and key not in self.active:
                        self.active[key] = sample["time"]
                        self.add(key, sample["time"], f"{LABELS[key]} stayed at or above {limit}% for 30 seconds.", TIPS[key])
                else:
                    self.pending.pop(key, None)
                    if key in self.active and value < limit - 3:
                        self.active.pop(key)
                        self.add(key, sample["time"], f"{LABELS[key]} recovered to {value}%.", "Keep watching for another increase.")

    def add(self, kind, when, message, tip, *, key=None, context=None):
        event = dict(kind=kind, time=when, message=message, tip=tip)
        self.events.appendleft(event)
        if kind in LIMITS and kind not in self.active:
            self.incidents.recover(kind, when, message)
        elif kind != "start":
            self.incidents.report(key or (kind,), event, context)

    def incident_list(self):
        with self.lock:
            return self.incidents.snapshot()

    def change_status(self, uid, status):
        with self.lock:
            return self.incidents.update(uid, status, stamp())

    def failures(self, records):
        with self.lock:
            fresh = [r for r in records if r[0] not in self.seen]
            matches = correlate(fresh, list(self.history))
            for identity, when, name, action in sorted(fresh, key=lambda r: r[1]):
                if identity not in self.seen:
                    self.seen.append(identity)
                    self.add("failure", when, f"{name} {action}.", TIPS["failure"],
                             key=("failure", name, action), context=matches.get(identity))
            self.failure_status = "Checking recent OS failure reports every 15 seconds"

    def run(self):
        sampler = Sampler()
        next_log = 0
        with self.lock:
            self.add("start", stamp(), "Monitoring started.", "Readings update every five seconds.")
        while not self.stop.is_set():
            start = time.monotonic()
            try:
                self.record(sampler.sample(), time.monotonic())
                self.error = None
            except (psutil.Error, OSError):
                self.error = "Could not read host metrics. Retrying automatically."
            if start >= next_log:
                next_log = start + 15
                try:
                    self.failures(list(read_failures(self.system)))
                except (OSError, subprocess.SubprocessError, ET.ParseError, ValueError, KeyError, AttributeError):
                    self.failure_status = "Failure reports unavailable. Check OS support and log permissions."
            self.stop.wait(max(0, 5 - (time.monotonic() - start)))

    def snapshot(self):
        with self.lock:
            return list(self.history), list(self.events), dict(self.active)


def answer(question, history, events, active):
    q = question.lower()
    if not history:
        return "Waiting for the first sample."
    latest = history[-1]
    if any(w in q for w in ("crash", "fail", "hang", "error", "stopped")):
        matches = [e for e in events if e["kind"] == "failure"]
        if not matches:
            return "No failure reports in the retained feed. Check the event source status for coverage."
        return "\n".join(f"{e['time']}  {e['message']} {e['tip']}" for e in matches[:5])
    field = next((k for k, words in {"cpu":("cpu","processor"), "memory":("memory","ram"), "disk":("disk","storage","space")}.items()
                  if any(w in q for w in words)), None)
    if field:
        peak = max(history, key=lambda h: h[field])
        text = f"{LABELS[field]} is at {latest[field]}%. Peak {peak[field]}% at {peak['time']}."
        top = latest["top"].get(field)
        if top:
            app = top[0]
            text += f" Largest current measured app by {field} is {app['name']} ({app[field]}{'%' if field == 'cpu' else ' MiB'})."
        if field == "disk":
            text += f" {latest['free_gib']} GiB free."
        return text + " " + TIPS[field]
    if any(w in q for w in ("happen","recent","event","alert","recover","history")):
        return "\n".join(f"{e['time']}  {e['message']}" for e in events[:5]) or "No events yet."
    if any(w in q for w in ("slow","health","wrong","problem","high","status")):
        return " ".join(TIPS[k] for k in active) or "No sustained resource alert. Short spikes or other problems may still affect performance."
    return "Try asking about CPU, memory, disk, recent events, crashes or system health."
