from pathlib import Path
from unittest.mock import patch
from streamlit.testing.v1 import AppTest


def test_render():
    from test_system import client, case
    client.post("/triage", json=case)
    response = client.get("/history")
    with patch("httpx.request", return_value=response):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "dashboard.py")).run(timeout=90)
        app.radio[0].set_value("Past checks").run(timeout=90)
        assert not app.exception
        assert len(app.metric) == 4


def test_partial_history():
    from test_system import client, case
    client.post("/triage", json=case | dict(cpu=None, memory=None, disk=None,
                                           details={"pod_phase": "Pending"}))
    with patch("httpx.request", return_value=client.get("/history?limit=1")):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "dashboard.py")).run(timeout=90)
        app.radio[0].set_value("Past checks").run(timeout=90)
        assert not app.exception
        assert "CPU, memory, disk" in app.warning[0].value


def test_guided_example():
    from test_system import client
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "dashboard.py"))
    with patch("httpx.request", side_effect=lambda method, url, **kw: client.post(
            "/triage", json=kw["json"], params=kw["params"])) as post:
        app.run(timeout=90)
        post.assert_not_called()
        app.button[0].click().run(timeout=90)
        assert not app.exception and "memory" in app.subheader[0].value
        assert post.call_args.kwargs["json"]["source"] == "synthetic"
        app.selectbox[0].select("An unrelated device disconnected").run(timeout=90)
        assert not app.subheader
        app.button[0].click().run(timeout=90)
        assert "enough evidence" in app.info[0].value


def test_manual_entry():
    from test_system import client
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "dashboard.py"))
    with patch("httpx.request", side_effect=lambda method, url, **kw: client.post(
            "/triage", json=kw["json"], params=kw["params"])) as post:
        app.run(timeout=90)
        app.radio[0].set_value("Check my own log").run(timeout=90)
        app.button[0].click().run(timeout=90)
        assert app.error
        post.assert_not_called()
        app.text_area[0].set_value("permission denied opening file")
        app.number_input[0].set_value(0)
        app.button[0].click().run(timeout=90)
        assert not app.exception
        assert post.call_args.kwargs["json"]["cpu"] is None
        assert app.warning


def test_api_offline():
    import httpx
    with patch("httpx.request", side_effect=httpx.ConnectError("offline")):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "dashboard.py")).run(timeout=90)
        app.button[0].click().run(timeout=90)
        assert "cannot reach" in app.error[0].value
