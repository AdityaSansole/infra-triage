from pathlib import Path
from unittest.mock import patch
from streamlit.testing.v1 import AppTest


def test_render():
    from test_system import client, case
    client.post("/triage", json=case)
    response = client.get("/history")
    with patch("httpx.request", return_value=response):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "dashboard.py")).run(timeout=90)
        assert not app.exception
        assert len(app.metric) == 4


def test_partial_history():
    from test_system import client, case
    client.post("/triage", json=case | dict(cpu=None, memory=None, disk=None,
                                           details={"pod_phase": "Pending"}))
    with patch("httpx.request", return_value=client.get("/history?limit=1")):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "dashboard.py")).run(timeout=90)
        assert not app.exception
        assert "cpu, memory, disk" in app.warning[0].value
