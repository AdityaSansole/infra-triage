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


def series(values):
    return [dict(time=(datetime(2026, 1, 1) + timedelta(seconds=5*i)).isoformat(),
                 cpu=x, memory=42, disk=55) for i, x in enumerate(values)]


def test_short_trend_and_spike():
    from evaluation.live_forecast import compare
    ramp = series([25]*18 + [60, 65, 70, 75, 80, 85, 90])
    result = compare(ramp)
    assert result["original"]["missed"] == 1
    assert result["combined"]["hits"] == 1
    assert not forecast(series([25]*23 + [89]))
    assert not forecast(series([25]*18 + [60, 65, 70, 78, 88, 83]))


def test_gap_recovery_and_cache():
    from evaluation.live_forecast import score
    rows = series([10]*24 + [0]*5 + list(range(66, 91)))
    del rows[24:29]
    assert not forecast(rows[:47])
    prediction = forecast(rows[:48])
    assert len(prediction) == 1
    prediction.clear()
    assert forecast(rows[:48])
    assert score(rows)["hits"] == 1
    assert sum(score(rows[:48]).values()) == 0


def test_current_pressure_without_forecast(monkeypatch):
    clock = Obj(monotonic=lambda: now)
    monkeypatch.setattr("copilot.__main__.time", clock)
    host = Monitor()
    client = TestClient(build(host, {}, "demo"))
    client.headers["Authorization"] = "Bearer demo"
    for i, row in enumerate(series([97]*7 + [54])):
        now = i * 5
        host.record(row, now)
        data = client.get("/status").json()
        if i == 0:
            assert data["pressure"][0]["sustained"] is False and not data["forecast"]
        if i == 6:
            assert data["pressure"][0]["sustained"]
            now += 16
            assert not client.get("/status").json()["pressure"]
    assert not data["pressure"]


def test_replay_monitor():
    from evaluation.replay_monitor import replay
    result = replay(240)
    assert result["opened"] == result["recovered"] == 4
    assert result["readings"] == 180


def test_dashboard_pressure_and_prediction(monkeypatch):
    from streamlit.testing.v1 import AppTest
    from copilot import panel
    data = dict(system="Test", reading=series([97])[0], incidents=[], sources={},
                events=[], message="Monitoring", forecast=["Disk may reach 95%"],
                pressure=[dict(resource="CPU", used=97, limit=90, sustained=False, tip="Check apps")])
    monkeypatch.setattr(panel, "request", lambda: data)
    app = AppTest.from_string("from copilot.panel import live\nlive()").run(timeout=30)
    assert not app.exception
    assert "High on this reading" in app.warning[0].value
    assert "Experimental forecast" in app.warning[1].value



def test_near_limit_is_observed_not_forecast():
    from time import monotonic
    host = Monitor()
    client = TestClient(build(host, {}, "test"))
    client.headers["Authorization"] = "Bearer test"
    for value, expected in [(87.9, False), (88, True), (89.9, True), (90, False)]:
        host.record(series([value])[0], monotonic())
        data = client.get("/status").json()
        assert bool(data["near_limit"]) == expected
        assert not data["forecast"]
        assert bool(data["pressure"]) == (value >= 90)


def test_memory_rebound_uses_prior_readings_only():
    from evaluation.live_forecast import compare
    rows = series([30]*25)
    for row in rows[-5:-1]:
        row["memory"] = 91
    rows[-1]["memory"] = 89.5
    from copilot.analysis import memory_rebound
    assert not memory_rebound(rows)
    rows[-6]["memory"] = 92
    alert, = forecast(rows)
    assert "5 of the previous 12" in alert
    target = dict(series([30]*26)[-1], memory=91)
    assert compare(rows + [target])["with_rebound"]["hits"] == 1
    target["memory"] = 88
    assert compare(rows + [target])["with_rebound"]["false_alerts"] == 1
    assert not forecast(rows[:-1] + [dict(rows[-1], memory=90)])
    assert not memory_rebound(rows[:-1] + [dict(rows[-1], memory=88.9)])
    assert not forecast(rows[:-1] + [dict(rows[-1], time=rows[-2]["time"])])


def test_local_dashboard_access(monkeypatch):
    from triage import local_access
    ui = Mock()
    monkeypatch.setattr(local_access, "st", ui)
    monkeypatch.delenv("NO_HOST_MONITOR", raising=False)
    ui.context.ip_address = None
    ui.get_option.return_value = "127.0.0.1"
    assert local_access.host_access()
    for address in ("0.0.0.0", "::", None):
        ui.get_option.return_value = address
        assert not local_access.host_access()
    ui.get_option.return_value = "127.0.0.1"
    ui.context.ip_address = "192.0.2.1"
    assert not local_access.host_access()
    ui.context.ip_address = None
    monkeypatch.setenv("NO_HOST_MONITOR", "1")
    assert not local_access.host_access()
