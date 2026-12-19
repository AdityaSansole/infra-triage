import json
import pytest
from infrastructure.capture_trial import matches
from infrastructure.review_trial import review


def observation(message, **status):
    return dict(snapshot=dict(message=message, restarts=1, cpu=None, memory=None, disk=None),
                details=dict(container_status=status, logs={"current": message}, events=[]))


def test_faults_need_evidence():
    assert not matches("crash", observation("missing config", waiting_reason="CrashLoopBackOff"))
    assert matches("memory", observation("", termination_reason="OOMKilled"))
    assert not matches("memory", observation("OOMKilled", termination_exit_code=137))
    assert not matches("network", observation("no ready endpoints"))
    assert matches("network", observation("no ready endpoints"), True)
    assert matches("permission", observation("secret.conf: permission denied"))
    assert matches("disk", observation("No space left on device"))
    assert not matches("image", observation("ErrImagePull", waiting_reason="ImagePullBackOff"))


def test_lab_evaluation_counts_deferred_runs(tmp_path):
    from evaluation.evaluate_lab import evaluate
    path = tmp_path / "sample.jsonl"
    healthy = dict(run_id="a", label="normal", message="health check passed", cpu=12,
                   memory=34, disk=50, restarts=0)
    crash = dict(healthy, run_id="b", label="crash", message="startup failure", disk=None)
    path.write_text(json.dumps(healthy) + "\n" + json.dumps(crash))
    result = evaluate(path)
    assert result["scored"] == 1 and result["missing_by_field"]["disk"] == 1
    assert result["anomaly"]["controls"] == 1 and result["anomaly"]["faults"] == 0
    assert result["text_only_all_runs"]["forest"]["total"] == 2
    assert "startup failure" not in json.dumps(result)


def test_review_requires_recovery_and_rejects_duplicate_pods(tmp_path):
    folder = tmp_path / "phase3b" / "captures"
    folder.mkdir(parents=True)
    normal = observation("health check passed", ready=True)
    normal["snapshot"]["restarts"] = 0
    crash = observation("missing config", waiting_reason="CrashLoopBackOff", termination_exit_code=1)
    for i, obs, name, label in [(1, crash, "01-crashloopbackoff", "crash"),
                                (2, normal, "00-healthy-control", "normal"),
                                (3, crash, "01-crashloopbackoff", "crash")]:
        uid = str(i) * 32
        record = dict(run_id=uid, scenario=name, expected=label, observation=obs,
                      pod_uid=label)
        record["observed_utc"] = f"2026-12-18T00:00:0{2 if label=='normal' else 1}+00:00"
        (folder / f"{uid}.json").write_text(json.dumps(record))
    with pytest.raises(ValueError, match="recovery"):
        review(tmp_path, "1"*32, "accept", "verified")
    review(tmp_path, "1"*32, "accept", "verified", "2"*32)
    row = json.loads((tmp_path / "reviewed.jsonl").read_text())
    assert row["cpu"] is None and row["label"] == "crash"
    with pytest.raises(ValueError, match="already represents"):
        review(tmp_path, "3"*32, "accept", "verified", "2"*32)
    review(tmp_path, "3"*32, "reject", "repeat")
    assert len((tmp_path / "reviewed.jsonl").read_text().splitlines()) == 1
