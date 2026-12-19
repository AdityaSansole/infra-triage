from datetime import datetime, timedelta
from types import SimpleNamespace as Obj
from unittest.mock import Mock

from fastapi.testclient import TestClient

from copilot.__main__ import build
from copilot.analysis import forecast
from copilot.sources import Watch, docker_rows, pod_rows
from triage.live import Monitor, stamp


def test_projection_requires_continuous_rise():
    rows = [dict(time=(datetime(2026, 1, 1) + timedelta(seconds=i*5)).isoformat(),
                 cpu=50+i, memory=20, disk=10) for i in range(30)]
    assert not forecast(rows[:23])
    assert len(forecast(rows)) == 1 and "55s" in forecast(rows)[0]
    assert not forecast(rows[:10] + rows[14:])
    assert not forecast([dict(row, cpu=45) for row in rows])


def test_docker_exit():
    client = Mock()
    client.containers.list.return_value = [
        Obj(id=str(i), attrs=dict(State="exited", Status=f"Exited ({i})")) for i in range(2)]
    ok, bad = docker_rows(client)
    assert not ok["issue"] and bad["issue"]


def test_pod_waiting():
    api = Mock()
    state = Obj(waiting=Obj(reason="CrashLoopBackOff"), terminated=None)
    status = Obj(init_container_statuses=[], container_statuses=[Obj(name="worker", state=state)],
                 conditions=None, phase="Running")
    api.list_namespaced_pod.return_value.items = [Obj(metadata=Obj(name="app"), status=status)]
    row, = pod_rows(api, "lab")
    assert row["issue"] and "CrashLoop" in row["state"]
    api.list_namespaced_pod.assert_called_once_with("lab", limit=101, _request_timeout=6)


def test_watch_transitions():
    row = dict(name="web", issue="check", state="dead", healthy=False)
    watch = Watch(Mock(side_effect=[[row], [row], RuntimeError("secret"),
                                    [dict(row, issue="", state="running", healthy=True)]]))
    watch.poll()
    watch.poll()
    assert len(watch.snapshot()["changes"]) == 1
    watch.poll()
    assert "secret" not in str(watch.snapshot()) and not watch.snapshot()["items"]
    watch.poll()
    assert "recovered" in watch.snapshot()["changes"][0]
    watch.last -= 40
    assert watch.snapshot()["status"] == "Stale"


def test_private_service(monkeypatch):
    host = Monitor()
    host.failures([(1, stamp(), "Demo", "crashed")])
    client = TestClient(build(host, {}, "demo"))
    assert client.get("/status").status_code == 401
    client.headers["Authorization"] = "Bearer demo"
    data = client.get("/status").json()
    assert data["reading"] is None
    uid = data["incidents"][0]["id"]
    monkeypatch.setattr("triage.engine.draft", Mock(side_effect=ValueError))
    response = client.post("/ask", json=dict(incident=uid, question="why", generate=True)).json()
    assert response["evidence"] and "No validated" in response["hypothesis"]


def test_log_privacy_and_opt_in():
    client = Mock()
    c = Mock(id="x", attrs={"State": "running"})
    client.containers.list.return_value = [c]
    c.logs.return_value = b"ERROR permission denied secret\nwarning secret"
    assert docker_rows(client)[0]["healthy"]
    c.logs.assert_not_called()
    row, = docker_rows(client, True)
    assert "secret" not in str(row) and "access denied" in row["state"]
    assert not row["healthy"] and "warning" in row["logs"]
    c.logs.side_effect = RuntimeError("secret")
    row, = docker_rows(client, True)
    assert row["logs"] == "Unavailable" and "secret" not in str(row)


def test_log_budget_and_kube_scope():
    api = Mock()
    status = Obj(phase="Running", conditions=[], init_container_statuses=[],
                 container_statuses=[Obj(name="web", state=None)])
    api.list_namespaced_pod.return_value.items = [
        Obj(metadata=Obj(name=str(i)), status=status) for i in range(6)]
    api.read_namespaced_pod_log.return_value = "No space left on device"
    rows = pod_rows(api, "lab", True)
    assert api.read_namespaced_pod_log.call_count == 4
    assert "disk full" in rows[0]["state"] and "logs" not in rows[-1]

def test_forecast_backtest():
    from evaluation.live_forecast import score
    rows = [dict(time=(datetime(2026, 1, 1) + timedelta(seconds=i*5)).isoformat(),
                 cpu=66+i, memory=20, disk=10) for i in range(25)]
    assert score(rows) == dict(hits=1, missed=0, false_alerts=0, quiet=2)
