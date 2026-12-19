"""Public collector contract through the real API and isolated SQLite storage."""
import json
from types import SimpleNamespace
import subprocess

import pytest
import collect
from test_system import client


@pytest.mark.parametrize("limits,usage,expected", [
    ({"cpu": "0.5", "memory": "1Gi"}, ("125m", "512Mi"), (25, 50)),
    ({}, ("125m", "512Mi"), (None, None)),
    ({"cpu": "100m", "memory": "128Mi"}, ("200m", "0Mi"), (None, 0)),
    ({"cpu": "100m", "memory": "128Mi"}, None, (None, None)),
])
def test_auto_to_history(monkeypatch, limits, usage, expected):
    pod = {"metadata": {"uid": "u"}, "spec": {"nodeName": "lab-node", "containers": [
        {"name": "app", "resources": {"limits": limits}}]},
        "status": {"phase": "Running", "containerStatuses": [
            {"name": "app", "restartCount": 1, "lastState": {"terminated": {"reason": "OOMKilled"}}}]}}

    def run(*args):
        assert "node" not in args and "nodes" not in args
        if "logs" in args:
            return "previous event" if "--previous" in args else "current event"
        if "events" in args:
            return '{"items":[]}'
        if "top" in args:
            if not usage:
                raise subprocess.CalledProcessError(1, args)
            return f"demo sidecar 9m 5Mi\ndemo app {usage[0]} {usage[1]}"
        if "--raw" in args or any("metrics.k8s.io" in arg for arg in args):
            raise subprocess.CalledProcessError(1, args)
        assert "get" in args and "pod" in args
        return json.dumps(pod)

    monkeypatch.setattr(collect, "run", run)
    snapshot = collect.collect(SimpleNamespace(context="kind-lab", namespace="lab", pod="demo",
                               container="app", cpu=None, memory=None, disk=None, auto_metrics=True))
    assert (snapshot["cpu"], snapshot["memory"]) == expected
    assert snapshot["disk"] is None
    assert all(part in snapshot["message"] for part in ("current event", "previous event", "OOMKilled"))
    assert snapshot["details"]["pod_phase"] == "Running"
    response = client.post("/triage", json=snapshot)
    assert response.status_code == 200, response.text
    row = client.get("/history?limit=1").json()[0]
    assert row["result"]["severity"] == "review"
    assert row["evidence"]["source"] == "lab/demo/app"
    assert row["evidence"]["disk"] is None
