from datetime import datetime, timezone, timedelta
from copilot.logs import annotate
from collections import deque
from threading import Lock
from time import monotonic

from triage.live import stamp


def docker_rows(client, logs=False):
    budget = 4
    rows = {}
    for container in client.containers.list(all=True, sparse=True, limit=101):
        data = container.attrs
        names = data.get("Names") or [container.id[:12]]
        state = data["State"]
        detail = data.get("Status", "")
        if "(unhealthy)" in detail or state in ("dead", "restarting") or (
                state == "exited" and not detail.startswith("Exited (0)")):
            issue = "Review health checks, exit code and recent container logs."
        else:
            issue = ""
        rows[container.id] = dict(name=names[0].lstrip("/"), state="unhealthy" if "(unhealthy)" in detail else state,
                                  issue=issue, healthy=state == "running" and not issue and "(health: starting)" not in detail)
        if (state == "exited" and issue and (data.get("Labels") or {}).get("infra-triage.recovery") == "start"):
            rows[container.id]["review"] = container.id[:12]
        if logs and budget and state == "running":
            budget -= 1
            since = datetime.now(timezone.utc) - timedelta(seconds=30)
            annotate(rows[container.id], lambda: container.logs(tail=100, since=since))
    return list(rows.values())


def pod_rows(api, namespace, logs=False):
    budget = 4
    pods = api.list_namespaced_pod(namespace, limit=101, _request_timeout=6)
    rows = []
    for pod in pods.items:
        status = pod.status
        reasons = []
        for c in (status.init_container_statuses or []) + (status.container_statuses or []):
            if not c.state:
                continue
            waiting, ended = c.state.waiting, c.state.terminated
            if waiting and waiting.reason not in ("ContainerCreating", "PodInitializing"):
                reasons.append(f"{c.name} {waiting.reason}")
            if ended and ended.exit_code:
                reasons.append(f"{c.name} {ended.reason or ended.exit_code}")
        ready = any(c.type == "Ready" and c.status == "True" for c in status.conditions or [])
        if status.phase == "Failed" or reasons:
            issue = "Check pod events and previous logs. Verify image access." if "Image" in str(reasons) else "Check pod events, previous logs and resource limits."
        else:
            issue = ""
        rows.append(dict(name=pod.metadata.name, state=", ".join(reasons) or status.phase,
                         issue=issue, healthy=ready and not issue))
        if logs and budget and status.phase == "Running" and status.container_statuses:
            budget -= 1
            annotate(rows[-1], lambda: api.read_namespaced_pod_log(
                pod.metadata.name, namespace, container=status.container_statuses[0].name,
                since_seconds=30, tail_lines=100, limit_bytes=65536, _request_timeout=3))
    return rows


class Watch:
    def __init__(self, read):
        self.read = read
        self.lock = Lock()
        self.changes = deque(maxlen=40)
        self.pending = {}
        self.last = 0
        self.data = {"status": "Connecting", "items": []}

    def poll(self):
        try:
            rows = self.read()
        except Exception:
            # SDK errors can include credentials and URLs.
            with self.lock:
                self.data = {"status": "Unavailable. Check connection and permissions.", "items": []}
            return
        with self.lock:
            now = stamp()
            self.last = monotonic()
            self.data = dict(time=now, status="First 100 only" if len(rows) > 100 else "Connected", items=rows[:100])
            for row in rows[:100]:
                name = row["name"]
                if row["issue"] and self.pending.get(name) != row["state"]:
                    self.pending[name] = row["state"]
                    self.changes.appendleft(f"{now} {name} {row['state']}")
                elif row["healthy"] and name in self.pending:
                    del self.pending[name]
                    self.changes.appendleft(f"{now} {name} recovered")
            while len(self.pending) > 500:
                self.pending.pop(next(iter(self.pending)))

    def snapshot(self):
        with self.lock:
            data = dict(self.data, changes=list(self.changes))
            if data.get("time") and monotonic() - self.last > 35:
                data.update(status="Stale", items=[])
            return data

    def run(self, stop):
        while not stop.is_set():
            self.poll()
            stop.wait(15)
