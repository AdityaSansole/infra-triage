import json
from triage.live import Monitor, answer, parse_failures


def reading(cpu=25):
    return dict(time="2026-01-01T00:00:00+00:00", cpu=cpu, memory=35, disk=20,
                free_gib=44, top={"memory":[{"name":"Editor","memory":500}], "cpu":[]})


def test_duration_recovery_and_suppression():
    m = Monitor()
    for t in range(0, 30, 5):
        m.record(reading(94), t)
    assert not m.events
    for t in (30, 35, 40):
        m.record(reading(94), t)
    assert len(m.events) == 1 and "cpu" in m.active
    m.record(reading(89), 45)
    assert m.active
    m.record(reading(20), 50)
    assert not m.active and "recovered" in m.events[0]["message"]


def test_interrupted_samples_and_retention():
    m = Monitor()
    m.record(reading(98), 0)
    m.record(reading(98), 80)
    assert not m.active
    for t in range(81, 300):
        m.record(reading(), t)
    assert len(m.history) == 180


def test_windows_failure_summary():
    xml = b"""<Events><Event xmlns="urn:test"><System><Provider Name="Application Error"/>
    <EventRecordID>8</EventRecordID><TimeCreated SystemTime="2026-01-01T00:00:00Z"/>
    </System><EventData><Data Name="AppName">C:/private/sample.exe</Data>
    <Data>private content</Data></EventData></Event></Events>"""
    m = Monitor()
    m.record(reading(), 0)
    for _ in range(2):
        m.failures(list(parse_failures("Windows", xml)))
    assert len(m.events) == 1
    result = answer("any crashes?", *m.snapshot())
    assert "sample.exe" in result and "private" not in result


def test_linux_and_questions():
    event = json.dumps(dict(__REALTIME_TIMESTAMP="1000000", __CURSOR="abc", UNIT="demo.service"))
    m = Monitor()
    m.failures(list(parse_failures("Linux", event.encode())))
    m.record(reading(), 0)
    assert "demo.service" in answer("what happened?", *m.snapshot())
    assert "Editor" in answer("highest memory?", *m.snapshot())
    assert "44 GiB" in answer("disk space?", *m.snapshot())
