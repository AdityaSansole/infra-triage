"""Phase 2 offline tests for collectors, unit conversions, fixtures, and Kubernetes lab scenarios."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from api import Snapshot
from collectors.common import calculate_percentage, parse_bytes, parse_cpu_millicores
from collectors.kubernetes_collector import collect_kubernetes
from collectors.linux_collector import collect_linux
from infrastructure.run_lab_scenarios import (
    SCENARIO_TARGETS,
    ensure_disposable_context,
    validate_all_manifests,
)

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures"


def _load_fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_k8s_quantity_parsing_and_percentage_calculation():
    assert calculate_percentage(100.001, 100) > 100
    assert parse_cpu_millicores("250m") == 250.0
    assert parse_cpu_millicores("500000000n") == 500.0
    assert parse_cpu_millicores("100000u") == 100.0
    assert parse_cpu_millicores("1.5") == 1500.0
    assert parse_cpu_millicores("0") == 0.0

    assert parse_bytes("128Mi") == 128 * 1024 * 1024
    assert parse_bytes("1Gi") == 1024**3
    assert parse_bytes("512Ki") == 512 * 1024
    assert parse_bytes("1000k") == 1_000_000
    assert parse_bytes("4096") == 4096.0

    assert calculate_percentage(95.0, 100.0) == 95.0
    # Preserves >100% bursts without silent clipping; missing/zero denominators return None.
    assert calculate_percentage(120.0, 100.0) == 120.0
    assert calculate_percentage(None, 100.0) is None
    assert calculate_percentage(50.0, None) is None
    assert calculate_percentage(50.0, 0.0) is None

    for bad in ("", "-10m", "250x", "nan", None, True):
        with pytest.raises(ValueError):
            parse_cpu_millicores(bad)
    for bad in ("", "-1Mi", "10Zb", "inf", False):
        with pytest.raises(ValueError):
            parse_bytes(bad)


def test_kubernetes_collector_metrics_api_and_snapshot_contract():
    pod_payload = _load_fixture("k8s_pod_high_cpu.json")
    metrics_payload = _load_fixture("k8s_metrics_pod.json")

    def fake_run(*args):
        assert "node" not in args and "nodes" not in args
        if args[3:5] == ("get", "--raw") and "/apis/metrics.k8s.io/" in args[5]:
            return metrics_payload
        if args[5:7] == ("get", "pod"):
            return pod_payload
        if args[5:7] == ("get", "events"):
            return json.dumps({"items": []})
        if args[5] == "logs":
            return "starting bounded CPU saturation loop"
        raise AssertionError(f"Unexpected command: {args}")

    result = collect_kubernetes(
        context="kind-lab",
        namespace="infra-triage-lab",
        pod="triage-high-cpu",
        container="app",
        disk=18.0,
        auto_metrics=True,
        runner=fake_run,
    )

    assert result["snapshot_ready"] is True
    snap = result["snapshot"]
    validated = Snapshot(**snap)
    assert validated.cpu == 95.0
    assert validated.memory == 75.0
    assert validated.disk == 18.0
    assert validated.restarts == 0

    metrics = result["details"]["metrics"]
    assert metrics["source"] == "metrics-api+manual"
    assert metrics["cpu_millicores"] == 95.0
    assert metrics["cpu_denominator"] == "container_limit"
    assert metrics["memory_denominator"] == "container_limit"
    assert metrics["disk_denominator"] == "manual"


def test_kubernetes_collector_kubectl_top_fallback_and_missing_limits():
    pod_obj = json.loads(_load_fixture("k8s_pod_high_cpu.json"))
    # Remove container limits: must NOT fall back to requests or node allocatable.
    pod_obj["spec"]["containers"][0]["resources"] = {"requests": {"cpu": "50m", "memory": "16Mi"}}
    top_output = _load_fixture("k8s_top_pod.txt")

    def fake_run(*args):
        assert "node" not in args and "nodes" not in args
        if args[3:5] == ("get", "--raw"):
            raise subprocess.CalledProcessError(1, args)
        if args[5:7] == ("get", "pod"):
            return json.dumps(pod_obj)
        if args[5:7] == ("get", "events"):
            return json.dumps({"items": []})
        if args[5:7] == ("top", "pod"):
            return top_output
        if args[5] == "logs":
            return "running"
        raise AssertionError(f"Unexpected command: {args}")

    result = collect_kubernetes(
        context="kind-lab",
        namespace="infra-triage-lab",
        pod="triage-high-cpu",
        container="app",
        auto_metrics=True,
        runner=fake_run,
    )

    metrics = result["details"]["metrics"]
    assert metrics["source"] == "kubectl-top"
    assert metrics["cpu_millicores"] == 88.0
    assert metrics["cpu_percent"] is None
    assert metrics["memory_percent"] is None
    assert metrics["disk_percent"] is None
    assert result["snapshot_ready"] is True
    validated = Snapshot(**result["snapshot"])
    assert validated.cpu is None
    assert validated.memory is None
    assert validated.disk is None


def test_kubernetes_oomkilled_and_permission_fixtures():
    oom_pod = _load_fixture("k8s_pod_oomkilled.json")
    events_payload = _load_fixture("k8s_events_warning.json")

    def fake_oom_run(*args):
        if args[3:5] == ("get", "--raw") or (len(args) > 5 and args[5] == "top"):
            raise subprocess.CalledProcessError(1, args)
        if args[5:7] == ("get", "pod"):
            return oom_pod
        if args[5:7] == ("get", "events"):
            return events_payload
        if args[5] == "logs" and "--previous" in args:
            return "allocating bounded test buffer inside 32Mi limit"
        if args[5] == "logs":
            raise subprocess.CalledProcessError(1, args)
        raise AssertionError(f"Unexpected command: {args}")

    oom_res = collect_kubernetes(
        context="kind-lab",
        namespace="infra-triage-lab",
        pod="triage-oomkilled",
        container="app",
        auto_metrics=True,
        runner=fake_oom_run,
    )
    assert oom_res["details"]["container_status"]["termination_reason"] == "OOMKilled"
    assert oom_res["details"]["container_status"]["termination_exit_code"] == 137
    assert oom_res["details"]["logs"]["previous"] == "allocating bounded test buffer inside 32Mi limit"
    assert oom_res["details"]["logs"]["current"] is None
    assert "10.244.0.15" not in oom_res["details"]["masked_message"]
    assert "[ip]" in oom_res["details"]["masked_message"]

    perm_pod = _load_fixture("k8s_pod_permission.json")

    def fake_perm_run(*args):
        if args[5:7] == ("get", "pod"):
            return perm_pod
        if args[5:7] == ("get", "events"):
            return json.dumps({"items": []})
        if args[5] == "logs":
            return "cat: can't open '/var/triage/secret.conf': Permission denied"
        raise AssertionError(f"Unexpected command: {args}")

    perm_res = collect_kubernetes(
        context="kind-lab",
        namespace="infra-triage-lab",
        pod="triage-permission-denied",
        container="reader",
        cpu=1.0,
        memory=5.0,
        disk=10.0,
        runner=fake_perm_run,
    )
    assert perm_res["snapshot_ready"] is True
    assert perm_res["details"]["init_container_statuses"][0]["termination_reason"] == "Completed"
    assert "Permission denied" in perm_res["snapshot"]["message"]


def test_linux_collector_with_disk_free_space_journal_and_systemd_failures():
    journal_lines = _load_fixture("linux_journal_warnings.jsonl")
    systemctl_json = _load_fixture("linux_systemctl_failed.json")

    def fake_run(*args):
        if args[0] == "journalctl":
            return journal_lines
        if args[0] == "systemctl" and "--output=json" in args:
            return systemctl_json
        if args[0] == "systemctl" and args[1] == "show":
            return "Id=triage-worker.service\nActiveState=failed\nSubState=failed\nResult=exit-code\nExecMainStatus=1\nNRestarts=4"
        raise AssertionError(f"Unexpected command: {args}")

    fake_psutil = SimpleNamespace(
        cpu_percent=lambda _interval: 44.5,
        cpu_count=lambda logical=True: 4,
        cpu_times_percent=lambda interval=None: SimpleNamespace(user=30.0, system=10.0, idle=55.5, iowait=4.5),
        virtual_memory=lambda: SimpleNamespace(percent=68.2, total=8 * 1024**3, available=2500 * 1024**2, used=5500 * 1024**2),
        swap_memory=lambda: SimpleNamespace(percent=12.0, total=2 * 1024**3, used=256 * 1024**2, free=1792 * 1024**2),
        disk_usage=lambda _path: SimpleNamespace(percent=91.5, total=40 * 1024**3, used=36 * 1024**3, free=4 * 1024**3),
        disk_partitions=lambda all=False: [SimpleNamespace(device="/dev/sda1", mountpoint="/", fstype="ext4")],
    )

    res = collect_linux(
        restarts=4,
        service="triage-worker.service",
        include_services=True,
        runner=fake_run,
        psutil_mod=fake_psutil,
    )

    assert res["snapshot_ready"] is True
    snap = res["snapshot"]
    validated = Snapshot(**snap)
    assert validated.source == "linux-host"
    assert validated.cpu == 44.5
    assert validated.memory == 68.2
    assert validated.disk == 91.5
    assert validated.restarts == 4
    assert "dummy-journal-secret" not in validated.message
    assert "10.0.0.55" not in validated.message
    assert "[redacted]" in validated.message
    assert "triage-worker.service" in validated.message

    details = res["details"]
    assert details["disk"]["free_bytes"] == 4 * 1024**3
    assert details["disk"]["free_gib"] == 4.0
    assert details["services"]["failed_count"] == 1
    assert details["services"]["target_service"]["n_restarts"] == 4
    assert details["journal"]["warning_count"] == 2


def test_linux_collector_graceful_fallback_without_systemd():
    def fake_run(*args):
        if args[0] == "journalctl":
            raise FileNotFoundError("journalctl missing")
        if args[0] == "systemctl":
            raise FileNotFoundError("systemctl missing")
        raise AssertionError(f"Unexpected command: {args}")

    fake_psutil = SimpleNamespace(
        cpu_percent=lambda _interval: 12.0,
        virtual_memory=lambda: SimpleNamespace(percent=40.0),
        disk_usage=lambda _path: SimpleNamespace(percent=30.0, total=100, used=30, free=70),
    )

    res = collect_linux(
        include_services=True,
        allow_journal_missing=True,
        runner=fake_run,
        psutil_mod=fake_psutil,
    )
    assert res["snapshot_ready"] is True
    assert res["snapshot"]["message"] == "no recent warnings"
    assert res["details"]["journal"]["status"] == "unavailable"
    assert res["details"]["services"]["status"] == "unavailable"
    assert res["details"]["disk"]["free_bytes"] == 70


def test_kubernetes_scenario_manifests_and_context_safety():
    errors = validate_all_manifests()
    assert errors == []
    assert len(SCENARIO_TARGETS) == 8

    assert ensure_disposable_context("kind-lab") == "kind-lab"
    assert ensure_disposable_context("minikube") == "minikube"
    assert ensure_disposable_context("docker-desktop") == "docker-desktop"

    for unsafe in ("prod-cluster", "aws-eks-shared", "gke_team_prod", "openshift-app"):
        with pytest.raises(SystemExit):
            ensure_disposable_context(unsafe)


def test_cleanup_is_limited_to_labeled_workloads(monkeypatch):
    from infrastructure import run_lab_scenarios as lab
    calls = []
    monkeypatch.setattr(lab, "_run_kubectl", calls.append)
    monkeypatch.setattr(lab.sys, "argv", ["lab", "cleanup", "--context", "kind-lab"])
    assert lab.main() == 0
    assert calls == [["--context", "kind-lab", "-n", "infra-triage-lab", "delete",
                      "pods,services", "-l", "app.kubernetes.io/part-of=infra-triage-lab",
                      "--ignore-not-found=true"]]


def test_apply_refuses_unrelated_namespace(monkeypatch):
    from infrastructure import run_lab_scenarios as lab
    def read_only(args):
        assert "get" in args and "apply" not in args
        return '{"metadata": {"labels": {}}}'
    monkeypatch.setattr(lab, "_run_kubectl", read_only)
    monkeypatch.setattr(lab.sys, "argv", ["lab", "apply", "--context", "kind-lab",
                                          "--scenario", "00-healthy-control"])
    with pytest.raises(SystemExit, match="disposable lab label"):
        lab.main()


def test_missing_deadline_blocks_apply(monkeypatch):
    from infrastructure import run_lab_scenarios as lab
    parse = lab.parse_manifest_documents
    def without_deadline(text):
        docs = parse(text)
        for doc in docs:
            doc["active_deadline_seconds"] = None
        return docs
    monkeypatch.setattr(lab, "parse_manifest_documents", without_deadline)
    monkeypatch.setattr(lab.sys, "argv", ["lab", "apply", "--context", "kind-lab",
                                          "--scenario", "00-healthy-control"])
    monkeypatch.setattr(lab, "_run_kubectl", lambda _: pytest.fail("unexpected cluster access"))
    with pytest.raises(SystemExit, match="deadline"):
        lab.main()
