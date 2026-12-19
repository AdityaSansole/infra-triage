from io import StringIO
import json
import pytest
from evaluation.compare_models import compare, lab_rows


def fixture(*changes):
    base = dict(run_id="run1", label="cpu", message="high cpu", cpu=97,
                memory=0, disk=10, restarts=0)
    return StringIO("\n".join(json.dumps(base | change) for change in changes))


def test_synthetic_comparison():
    report = compare()
    assert report["scored"] == 160 and report["templates"] == 16
    assert len(report["models"]) == 6
    for stats in report["models"].values():
        assert sum(map(sum, stats["confusion"])) == 160
        assert 0 <= stats["macro_f1"] <= 1


def test_pending_cases_excluded():
    report = compare(fixture({"disk": None}))
    assert report["incomplete"] == 1 and report["models"] == {}
    assert lab_rows(fixture({})).memory.iloc[0] == 0


def test_lab_report_contains_only_aggregates():
    report = compare(fixture({"message": "private evidence"}, {"run_id": "run2", "cpu": None}))
    assert report["scored"] == report["incomplete"] == 1
    assert report["labels_scored"] == ["cpu"]
    assert "private evidence" not in json.dumps(report)


@pytest.mark.parametrize("change", [
    {"label": "unverified"}, {"cpu": 101}, {"disk": False},
    {"restarts": 1.5}, {"run_id": " "}, {"message": None},
])
def test_reject_invalid_observations(change):
    with pytest.raises(ValueError):
        lab_rows(fixture(change))


def test_reject_repeated_run():
    with pytest.raises(ValueError):
        lab_rows(fixture({}, {"run_id": " run1 "}))
