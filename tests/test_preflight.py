"""Offline mocked-subprocess tests for infrastructure/preflight.py."""
from __future__ import annotations

import json
import subprocess
from types import SimpleNamespace

import pytest

from infrastructure import preflight


def _proc(returncode: int = 0, stdout: str = "", stderr: str = "") -> SimpleNamespace:
    return SimpleNamespace(returncode=returncode, stdout=stdout, stderr=stderr)


def _node_payload(ready_status: str = "True", name: str = "kind-lab-control-plane") -> str:
    return json.dumps(
        {
            "apiVersion": "v1",
            "kind": "NodeList",
            "items": [
                {
                    "metadata": {"name": name},
                    "status": {
                        "addresses": [{"type": "InternalIP", "address": "172.18.0.2"}],
                        "conditions": [
                            {"type": "MemoryPressure", "status": "False"},
                            {"type": "Ready", "status": ready_status},
                        ],
                    },
                }
            ],
        }
    )


def _metrics_api_payload(include_pods: bool = True) -> str:
    resources = [{"name": "nodes", "namespaced": False}]
    if include_pods:
        resources.append({"name": "pods", "namespaced": True})
    return json.dumps(
        {
            "kind": "APIResourceList",
            "groupVersion": "metrics.k8s.io/v1beta1",
            "resources": resources,
        }
    )


def test_preflight_all_ready(monkeypatch):
    recorded_calls = []

    def fake_run(cmd, **kwargs):
        recorded_calls.append((cmd, kwargs))
        assert kwargs["capture_output"] is True
        assert kwargs["text"] is True
        assert kwargs["check"] is False
        assert kwargs["timeout"] == 4.0

        if cmd[:2] == ["docker", "info"]:
            return _proc(0, stdout="27.3.1\n")
        if cmd[:3] == ["kubectl", "version", "--client"]:
            return _proc(0, stdout='{"clientVersion": {"gitVersion": "v1.31.0"}}')
        if cmd == ["kubectl", "--context", "kind-lab", "get", "nodes", "-o", "json"]:
            return _proc(0, stdout=_node_payload("True", name="secret-node-host-01"))
        if cmd == ["kubectl", "--context", "kind-lab", "get", "--raw", "/apis/metrics.k8s.io/v1beta1"]:
            return _proc(0, stdout=_metrics_api_payload())
        raise AssertionError(f"Unexpected command: {cmd}")

    monkeypatch.setattr(preflight.subprocess, "run", fake_run)

    report = preflight.run_preflight(context="kind-lab", timeout=4.0)
    assert report["overall_status"] == "pass"
    assert report["ready_for_lab"] is True
    assert report["context_supplied"] is True
    assert report["context_valid"] is True
    assert report["timeout_seconds"] == 4.0
    assert report["summary"] == {"pass": 5, "fail": 0, "skip": 0}
    for name in ("docker_server", "kubectl_client", "context", "node_ready", "metrics_api"):
        assert report["checks"][name]["status"] == "pass"
    assert report["checks"]["node_ready"]["ready_nodes"] == 1
    assert report["checks"]["node_ready"]["total_nodes"] == 1
    assert len(recorded_calls) == 4

    serialized = json.dumps(report)
    for sensitive in ("secret-node-host-01", "172.18.0.2", "kind-lab", "27.3.1", "v1.31.0"):
        assert sensitive not in serialized


def test_preflight_omitted_context_skips_cluster_without_contacting_cluster(monkeypatch, capsys):
    cmds = []

    def fake_run(cmd, **kwargs):
        cmds.append(cmd)
        if cmd[:2] == ["docker", "info"]:
            return _proc(0, stdout="27.3.1\n")
        if cmd[:3] == ["kubectl", "version", "--client"]:
            return _proc(0, stdout="{}")
        raise AssertionError(f"Cluster must not be contacted without context: {cmd}")

    monkeypatch.setattr(preflight.subprocess, "run", fake_run)

    exit_code = preflight.main([])
    assert exit_code == 0
    assert len(cmds) == 2

    report = json.loads(capsys.readouterr().out)
    assert report["overall_status"] == "skip"
    assert report["ready_for_lab"] is False
    assert report["context_supplied"] is False
    assert report["context_valid"] is False
    assert report["summary"] == {"pass": 2, "fail": 0, "skip": 3}
    assert report["checks"]["context"]["status"] == "skip"
    assert report["checks"]["node_ready"]["status"] == "skip"
    assert report["checks"]["metrics_api"]["status"] == "skip"


@pytest.mark.parametrize(
    "bad_context",
    [
        "",
        "   ",
        "prod-cluster",
        "aws-eks-shared",
        "gke_team_prod",
        "aks-staging",
        "openshift-app",
        "kind-prod",
        "custom-remote",
        " kind-lab",
        "--server=https://example.invalid",
    ],
)
def test_preflight_refused_context_never_contacts_cluster(monkeypatch, bad_context):
    cmds = []

    def fake_run(cmd, **kwargs):
        cmds.append(cmd)
        if cmd[:2] == ["docker", "info"]:
            return _proc(0, stdout="27.3.1\n")
        if cmd[:3] == ["kubectl", "version", "--client"]:
            return _proc(0, stdout="{}")
        raise AssertionError(f"Unexpected cluster command for refused context: {cmd}")

    monkeypatch.setattr(preflight.subprocess, "run", fake_run)

    report = preflight.run_preflight(context=bad_context)
    assert report["overall_status"] == "fail"
    assert report["ready_for_lab"] is False
    assert report["context_supplied"] is True
    assert report["context_valid"] is False
    assert report["checks"]["context"]["status"] == "fail"
    assert report["checks"]["context"]["reason"] == "refused_context"
    assert report["checks"]["node_ready"]["status"] == "skip"
    assert report["checks"]["metrics_api"]["status"] == "skip"
    assert len(cmds) == 2

    # Direct helper guards must also refuse without running subprocesses.
    assert preflight.check_node_ready(bad_context)["reason"] == "refused_context"
    assert preflight.check_metrics_api(bad_context)["reason"] == "refused_context"
    assert len(cmds) == 2


def test_preflight_unavailable_docker_node_not_ready_and_unreachable_cluster(monkeypatch):
    def fake_not_ready(cmd, **kwargs):
        if cmd[:2] == ["docker", "info"]:
            return _proc(
                1,
                stdout="",
                stderr="Cannot connect to Docker daemon token=raw-secret-123 at 10.0.0.55",
            )
        if cmd[:3] == ["kubectl", "version", "--client"]:
            return _proc(0, stdout="{}")
        if cmd[2:5] == ["kind-lab", "get", "nodes"]:
            return _proc(0, stdout=_node_payload("False"))
        if cmd[2:5] == ["kind-lab", "get", "--raw"]:
            return _proc(0, stdout=_metrics_api_payload())
        raise AssertionError(f"Unexpected command: {cmd}")

    monkeypatch.setattr(preflight.subprocess, "run", fake_not_ready)

    report = preflight.run_preflight(context="kind-lab")
    assert report["overall_status"] == "fail"
    assert report["ready_for_lab"] is False
    assert report["checks"]["docker_server"]["status"] == "fail"
    assert report["checks"]["docker_server"]["reason"] == "unavailable"
    assert report["checks"]["node_ready"]["status"] == "fail"
    assert report["checks"]["node_ready"]["reason"] == "node_not_ready"
    assert report["checks"]["node_ready"]["ready_nodes"] == 0
    assert report["checks"]["node_ready"]["total_nodes"] == 1
    assert report["checks"]["metrics_api"]["status"] == "pass"
    serialized = json.dumps(report)
    assert "raw-secret-123" not in serialized
    assert "10.0.0.55" not in serialized

    def fake_cluster_down(cmd, **kwargs):
        if cmd[:2] == ["docker", "info"]:
            return _proc(0, stdout="27.3.1")
        if cmd[:3] == ["kubectl", "version", "--client"]:
            return _proc(0, stdout="{}")
        if cmd[2:5] == ["minikube", "get", "nodes"]:
            raise subprocess.CalledProcessError(1, cmd, output="", stderr="Bearer secret-token")
        raise AssertionError(f"Metrics API should be skipped when cluster is unreachable: {cmd}")

    monkeypatch.setattr(preflight.subprocess, "run", fake_cluster_down)
    down_report = preflight.run_preflight(context="minikube")
    assert down_report["checks"]["node_ready"]["status"] == "fail"
    assert down_report["checks"]["node_ready"]["reason"] == "unavailable"
    assert down_report["checks"]["metrics_api"]["status"] == "skip"
    assert down_report["checks"]["metrics_api"]["reason"] == "cluster_unavailable"
    assert "secret-token" not in json.dumps(down_report)


def test_preflight_missing_executable(monkeypatch):
    def fake_missing(cmd, **kwargs):
        raise FileNotFoundError(cmd[0])

    monkeypatch.setattr(preflight.subprocess, "run", fake_missing)

    report = preflight.run_preflight(context="kind-lab")
    assert report["overall_status"] == "fail"
    assert report["ready_for_lab"] is False
    assert report["checks"]["docker_server"]["status"] == "fail"
    assert report["checks"]["docker_server"]["reason"] == "missing_executable"
    assert report["checks"]["kubectl_client"]["status"] == "fail"
    assert report["checks"]["kubectl_client"]["reason"] == "missing_executable"
    assert report["checks"]["context"]["status"] == "pass"
    assert report["checks"]["node_ready"]["status"] == "skip"
    assert report["checks"]["node_ready"]["reason"] == "kubectl_unavailable"
    assert report["checks"]["metrics_api"]["status"] == "skip"
    assert report["checks"]["metrics_api"]["reason"] == "kubectl_unavailable"


def test_preflight_timeouts_and_timeout_bounds(monkeypatch):
    def fake_timeout(cmd, **kwargs):
        if cmd[:2] == ["docker", "info"]:
            raise subprocess.TimeoutExpired(cmd=cmd, timeout=kwargs["timeout"])
        if cmd[:3] == ["kubectl", "version", "--client"]:
            return _proc(0, stdout="{}")
        if cmd[2:5] == ["k3d-lab", "get", "nodes"]:
            raise subprocess.TimeoutExpired(cmd=cmd, timeout=kwargs["timeout"])
        raise AssertionError(f"Unexpected command after node timeout: {cmd}")

    monkeypatch.setattr(preflight.subprocess, "run", fake_timeout)

    report = preflight.run_preflight(context="k3d-lab", timeout=2.5)
    assert report["overall_status"] == "fail"
    assert report["checks"]["docker_server"]["reason"] == "timeout"
    assert report["checks"]["kubectl_client"]["status"] == "pass"
    assert report["checks"]["node_ready"]["reason"] == "timeout"
    assert report["checks"]["metrics_api"]["status"] == "skip"
    assert report["checks"]["metrics_api"]["reason"] == "cluster_unavailable"

    def fake_metrics_timeout(cmd, **kwargs):
        if cmd[:2] == ["docker", "info"]:
            return _proc(0)
        if cmd[:3] == ["kubectl", "version", "--client"]:
            return _proc(0)
        if cmd[2:5] == ["docker-desktop", "get", "nodes"]:
            return _proc(0, stdout=_node_payload("True"))
        if cmd[2:5] == ["docker-desktop", "get", "--raw"]:
            raise subprocess.TimeoutExpired(cmd=cmd, timeout=kwargs["timeout"])
        raise AssertionError(f"Unexpected command: {cmd}")

    monkeypatch.setattr(preflight.subprocess, "run", fake_metrics_timeout)
    metrics_to_report = preflight.run_preflight(context="docker-desktop", timeout=1.0)
    assert metrics_to_report["checks"]["metrics_api"]["status"] == "fail"
    assert metrics_to_report["checks"]["metrics_api"]["reason"] == "timeout"

    for invalid_timeout in (0, -1, 31, float("inf"), float("nan"), True):
        with pytest.raises(ValueError):
            preflight.run_preflight(timeout=invalid_timeout)

    with pytest.raises(SystemExit) as exc_info:
        preflight.main(["--timeout", "60"])
    assert exc_info.value.code == 2


def test_preflight_absent_metrics(monkeypatch, capsys):
    def fake_absent_metrics(cmd, **kwargs):
        if cmd[:2] == ["docker", "info"]:
            return _proc(0)
        if cmd[:3] == ["kubectl", "version", "--client"]:
            return _proc(0)
        if cmd[2:5] == ["kind-lab", "get", "nodes"]:
            return _proc(0, stdout=_node_payload("True"))
        if cmd[2:5] == ["kind-lab", "get", "--raw"]:
            return _proc(1, stdout="", stderr="Error from server (NotFound)")
        raise AssertionError(f"Unexpected command: {cmd}")

    monkeypatch.setattr(preflight.subprocess, "run", fake_absent_metrics)

    exit_code = preflight.main(["--context", "kind-lab"])
    assert exit_code == 1
    report = json.loads(capsys.readouterr().out)
    assert report["overall_status"] == "fail"
    assert report["ready_for_lab"] is False
    assert report["checks"]["node_ready"]["status"] == "pass"
    assert report["checks"]["metrics_api"]["status"] == "fail"
    assert report["checks"]["metrics_api"]["reason"] == "metrics_unavailable"

    def fake_empty_resources(cmd, **kwargs):
        if cmd[:2] == ["docker", "info"]:
            return _proc(0)
        if cmd[:3] == ["kubectl", "version", "--client"]:
            return _proc(0)
        if cmd[2:5] == ["kind-lab", "get", "nodes"]:
            return _proc(0, stdout=_node_payload("True"))
        if cmd[2:5] == ["kind-lab", "get", "--raw"]:
            return _proc(0, stdout=json.dumps({"kind": "APIResourceList", "resources": []}))
        raise AssertionError(f"Unexpected command: {cmd}")

    monkeypatch.setattr(preflight.subprocess, "run", fake_empty_resources)
    empty_report = preflight.run_preflight(context="kind-lab")
    assert empty_report["checks"]["metrics_api"]["status"] == "fail"
    assert empty_report["checks"]["metrics_api"]["reason"] == "metrics_unavailable"


def test_node_metrics_alone_do_not_support_pod_collection():
    def only_nodes(cmd, **kwargs):
        return _proc(0, stdout=_metrics_api_payload(include_pods=False))
    check = preflight.check_metrics_api("kind-lab", runner=only_nodes)
    assert check["status"] == "fail"
    assert check["reason"] == "metrics_unavailable"
