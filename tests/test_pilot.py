from pathlib import Path
from evaluation.pilot import schedule
from streamlit.testing.v1 import AppTest


def test_balanced_pilot():
    for seed in range(20):
        cases = schedule(seed)
        assert len({c["prompt"] for c in cases}) == 8
        for key in {c["key"] for c in cases}:
            assert sorted(c["assisted"] for c in cases if c["key"] == key) == [False, True]
        assert sum(c["assisted"] for c in cases[:4]) == 2


def test_pilot_render():
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "evaluation/pilot.py")).run(timeout=30)
    app.button[0].click().run(timeout=30)
    for _ in range(8):
        app.button[0].click().run(timeout=30)
    assert not app.exception
    assert len(app.session_state["rows"]) == 8
    assert app.success[0].value == "Pilot complete"
