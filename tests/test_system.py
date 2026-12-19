import os
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["DENSE"] = "0"
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
import api
from triage import engine
from triage.data import samples

api.db = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
api.schema.create_all(api.db)
client = TestClient(api.app)
case = dict(message="OOMKilled memory limit", cpu=30, memory=98, disk=45, restarts=3)


def test_inputs():
    for item in (dict(cpu=101), dict(message="  "), dict(disk=-1), dict(label="memory")):
        assert client.post("/triage", json=case | item).status_code == 422


def test_evidence():
    result = client.post("/triage", json=case).json()["result"]
    assert result["source"]["id"] == "memory"
    assert result["severity"] == "high"
    assert result["draft"] is None


def test_redaction():
    client.post("/triage", json=case | dict(message="10.1.1.1 Authorization: Bearer xyz"))
    stored = client.get("/history?limit=1").json()[0]
    assert stored["evidence"]["message"] == "[ip] [redacted]"


def test_abstention():
    result = client.post("/triage", json=case | dict(message="xyzzy")).json()["result"]
    assert result["source"] is None


def test_fallback(monkeypatch):
    def fail(*args):
        raise ValueError()
    monkeypatch.setattr(engine, "draft", fail)
    result = client.post("/triage?generate=true", json=case).json()["result"]
    assert result["source"] and "generation_error" in result


def test_split():
    assert set(samples().message).isdisjoint(samples(True).message)


def test_demo():
    assert len(client.post("/demo").json()) == 16


def test_missing_metrics_are_never_imputed(monkeypatch):
    def fail(*args):
        raise AssertionError("Combined inference must not run on partial evidence")
    monkeypatch.setattr(api, "diagnose", fail)
    details = dict(pod_phase="Pending", metric_notes=["token=fake"], failed_services=["demo.service"],
                   disk_free_bytes=0)
    r = client.post("/triage?generate=true", json=case | dict(cpu=0, memory=None, disk=None, details=details))
    assert r.status_code == 200
    row = client.get("/history?limit=1").json()[0]
    assert row["evidence"]["cpu"] == 0 and row["evidence"]["memory"] is None
    assert row["evidence"]["details"]["metric_notes"] == ["[redacted]"]
    assert row["result"]["missing_metrics"] == ["memory", "disk"]
    assert row["result"]["severity"] == "review"
    assert row["result"]["suggestion"] == "memory"
    assert row["result"]["source"]["category"] == "memory"
    assert all(row["result"][key] is None for key in ("anomaly", "prediction", "vote", "draft"))


def test_unknown_partial_case_is_deferred():
    r = client.post("/triage", json=case | dict(message="USB device disconnected", disk=None))
    assert r.json()["result"]["source"] is None
    assert r.json()["result"]["severity"] == "review"


def test_details_validation_and_compatibility():
    for details in [{"disk_free_bytes": -1}, {"extra": "no"}]:
        assert client.post("/triage", json=case | dict(details=details)).status_code == 422
    response = client.post("/triage", json=case | dict(details={"disk_free_bytes": 400}))
    assert response.json()["result"]["prediction"] == "memory"


def test_collector_to_history(monkeypatch):
    import json
    import subprocess
    from types import SimpleNamespace
    import collect

    args = SimpleNamespace(context="lab", namespace="dev", pod="demo", container="web",
                           cpu=0, memory=0, disk=40)
    status = {"name": "web", "restartCount": 0, "state": {"waiting": {"reason": "ImagePullBackOff"}}}

    def fake_run(*cmd):
        if "logs" in cmd:
            raise subprocess.TimeoutExpired(cmd, 20)
        if "events" in cmd:
            return json.dumps({"items": [{"type": "Warning", "message": "registry access_token=dummy"}]})
        return json.dumps({"metadata": {"uid": "example"}, "status": {"containerStatuses": [status]}})

    monkeypatch.setattr(collect, "run", fake_run)
    snapshot = collect.collect(args)
    response = client.post("/triage", json=snapshot)
    assert response.status_code == 200
    saved = client.get("/history?limit=1").json()[0]
    assert saved["id"] == response.json()["id"]
    assert saved["evidence"] == snapshot
    assert saved["evidence"]["message"] == "ImagePullBackOff registry [redacted]"
