from pathlib import Path
from datetime import datetime, timedelta

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
import pytest

from copilot.archive import Archive
from copilot.pressure import predicted
from triage.access import Guard, headers


def test_archive_restart(tmp_path):
    url = "sqlite:///" + (tmp_path / "archive.db").as_posix()
    a = Archive(url)
    item = dict(id=1, timeline=[("when", "what")], status="Open")
    a.save([item])
    a.save([dict(item, status="Resolved")])
    a.db.dispose()
    b = Archive(url)
    assert b.recent()[0]["incident"]["status"] == "Resolved"
    b.save([item])
    assert len(b.recent()) == 2
    b.db.dispose()


def test_api_auth(monkeypatch):
    token = "a" * 32
    monkeypatch.setenv("TRIAGE_API_TOKEN", token)
    app = FastAPI(dependencies=[Depends(Guard(token, limit=1))])
    app.get("/")(lambda: True)
    client = TestClient(app)
    assert client.get("/").status_code == 401
    client.headers.update(headers("http://127.0.0.1:8000"))
    assert client.get("/").status_code == 200
    assert client.get("/").status_code == 429
    with pytest.raises(ValueError):
        headers("https://untrusted.invalid")


def test_learned_pressure(monkeypatch):
    start = datetime(2026, 1, 1)
    items = [dict(time=(start + timedelta(seconds=i*5)).isoformat(), memory=94) for i in range(24)]
    items[-1]["memory"] = 89
    assert predicted(items)
    from copilot.analysis import forecast
    monkeypatch.setenv("TRIAGE_SENSITIVE_FORECAST", "1")
    assert "based on recent usage" in forecast([dict(row, cpu=10, disk=20) for row in items])[0]
    assert not predicted(items[:-1])
    assert not predicted([dict(i, memory=89) for i in items])
    items[-1]["time"] = items[-2]["time"]
    assert not predicted(items)


def test_dashboard_login(monkeypatch):
    from streamlit.testing.v1 import AppTest
    monkeypatch.setenv("TRIAGE_DASHBOARD_PASSWORD", "local-test-pass")
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "dashboard.py")).run(timeout=60)
    assert not app.radio
    app.text_input[0].set_value("local-test-pass")
    app.button[0].click().run(timeout=60)
    assert not app.exception and app.radio
    app.button[0].click().run(timeout=60)
    assert not app.radio
