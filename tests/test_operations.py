from unittest.mock import Mock

import pytest

from copilot.alerts import notify_loop
from copilot.recover import LABEL, recover
from copilot.remote import linux_rows
from triage.telemetry import live_reply


def test_live_evidence(monkeypatch):
    model = Mock(return_value={"diagnosis": "Check memory."})
    monkeypatch.setattr("triage.assistant.draft", model)
    data = dict(reading=dict(time="12:00", cpu=15, memory=95, disk=30,
                             top={"memory": [dict(name="Editor", memory=2048)]}))
    result = live_reply("Why is it slow?", data, "This computer", True)
    assert result["source"]["id"] == "host.memory"
    assert "Editor" in result["evidence"] and "95%" in str(model.call_args)
    assert "No fresh" in live_reply("why", {}, "This computer", True)["answer"]
    model.assert_called_once()


def test_remote(monkeypatch):
    runner = Mock(return_value=Mock(stdout=b'{"cpu":30,"memory":40,"disk":97,"failed":2}'))
    monkeypatch.setattr("copilot.remote.subprocess.run", runner)
    with pytest.raises(ValueError):
        linux_rows("-bad")
    runner.assert_not_called()
    rows = linux_rows("lab")
    assert "-oStrictHostKeyChecking=yes" in runner.call_args.args[0]
    assert rows[2]["issue"] and rows[3]["issue"]
    data = {"sources": {"Linux / lab": dict(items=rows, time="15:00")}}
    result = live_reply("disk usage", data, "Linux / lab", False)
    assert "97%" in result["evidence"] and "2 failed" in result["evidence"]
    runner.return_value.stdout = b'{"cpu":130,"memory":40,"disk":97,"failed":2}'
    with pytest.raises(ValueError):
        linux_rows("lab")


def test_notify_once():
    host, watch, send = Mock(), Mock(), Mock()
    host.stop.wait.side_effect = [False, False, True]
    host.incident_list.return_value = [dict(id=3, status="Open")]
    watch.snapshot.return_value = dict(status="Connected", items=[dict(name="app", state="dead", issue="failed")])
    notify_loop(host, {"Docker": watch}, send)
    send.assert_called_once_with(2)


def test_recovery_gate():
    c = Mock(id="123456789abc", attrs={"Config": {"Labels": {}},
            "State": dict(Status="exited", Running=False, ExitCode=2, FinishedAt="one")})
    with pytest.raises(ValueError):
        recover(c, lambda _: "START " + c.id)
    c.attrs["Config"]["Labels"][LABEL] = "start"
    assert "Cancelled" in recover(c, lambda _: "yes")
    def race(_):
        c.attrs["State"]["FinishedAt"] = "two"
        return "START " + c.id
    with pytest.raises(ValueError):
        recover(c, race)
    c.start.assert_not_called()
    recover(c, lambda _: "START " + c.id)
    c.start.assert_called_once_with()
