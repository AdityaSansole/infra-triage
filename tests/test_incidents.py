from triage.live import Monitor
from triage.incidents import correlate


def sample(t, cpu=20):
    return dict(time=f"2026-01-01T00:00:{t:02d}+00:00", cpu=cpu, memory=35, disk=45)


def failure(uid, t, name="Editor"):
    return (uid, f"2026-01-01T00:00:{t:02d}.5000000Z", name, "crashed")


def test_correlate_uses_preceding_reading_only():
    rows = [sample(10, 40), sample(20, 90)]
    report = correlate([failure(1, 5), failure(2, 19), failure(3, 51)], rows)
    assert set(report) == {2}
    assert "CPU 40%" in report[2]


def test_repeated_reports_and_reopen():
    m = Monitor()
    m.record(sample(5), 0)
    m.failures([failure(1, 6), failure(1, 6), failure(2, 7)])
    item, = m.incident_list()
    assert item["count"] == 2
    assert m.change_status(item["id"], "Investigating")
    assert m.change_status(item["id"], "Resolved")
    m.failures([failure(2, 7)])
    assert m.incident_list()[0]["status"] == "Resolved"
    m.failures([failure(3, 8), failure(4, 9, "Other")])
    items = m.incident_list()
    assert len(items) == 2
    assert items[1]["status"] == "Open" and items[1]["count"] == 3
    assert item["count"] == 2


def test_resource_recovery_is_automatic():
    m = Monitor()
    for t in range(0, 31, 5):
        m.record(sample(t, 95), t)
    assert not m.change_status(1, "Resolved")
    m.record(sample(35), 35)
    assert m.incident_list()[0]["status"] == "Resolved"


def test_incident_panel():
    from streamlit.testing.v1 import AppTest
    app = AppTest.from_string("""
from triage.live import Monitor
from triage.live_ui import incident_panel
import streamlit as st
if "monitor" not in st.session_state:
    m = Monitor()
    m.failures([(1, "2026-01-01T00:00:00Z", "Test", "crashed")])
    st.session_state.monitor = m
incident_panel(st.session_state.monitor)
""").run(timeout=30)
    assert not app.exception
    app.button[0].click().run(timeout=30)
    assert app.session_state.monitor.incident_list()[0]["status"] == "Investigating"
    app.button[0].click().run(timeout=30)
    assert app.success
    app.checkbox[0].check().run(timeout=30)
    assert not app.exception and len(app.button) == 0


def test_event_window_includes_boundary_and_skips_bad_timestamps():
    rows = [sample(0), dict(sample(12), time="bad")]
    events = [(1, "2026-01-01T00:00:30Z", "Demo", "failed"),
              (2, "2026-01-01T00:00:30.000001Z", "Demo", "failed"),
              (3, "invalid", "Demo", "failed")]
    assert set(correlate(events, rows)) == {1}
    assert not correlate(events, rows[1:])
