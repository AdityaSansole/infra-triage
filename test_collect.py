import json
import subprocess
from types import SimpleNamespace
import pytest
import collect


EXPECTED_KEYS = {"source", "message", "cpu", "memory", "disk", "restarts"}


def _args(**overrides):
    base = dict(
        pod="web-pod",
        container="web",
        context="lab-ctx",
        namespace="lab-ns",
        cpu=25.0,
        memory=60.0,
        disk=40.0,
        restarts=0,
    )
    base.update(overrides)
    return SimpleNamespace(**base)


def _assert_snapshot_shape(snapshot):
    assert set(snapshot.keys()) == EXPECTED_KEYS
    assert isinstance(snapshot["source"], str) and snapshot["source"]
    assert isinstance(snapshot["message"], str) and snapshot["message"]
    for metric in ("cpu", "memory", "disk"):
        val = snapshot[metric]
        assert not isinstance(val, bool)
        assert isinstance(val, (int, float))
        assert 0 <= val <= 100
    restarts = snapshot["restarts"]
    assert not isinstance(restarts, bool)
    assert isinstance(restarts, int)
    assert restarts >= 0


def test_waiting_pod_logs_fail_keeps_reason_events_and_masks_token(monkeypatch):
    pod_json = {
        "metadata": {"uid": "pod-uid-1"},
        "status": {
            "containerStatuses": [
                {
                    "name": "web",
                    "restartCount": 0,
                    "state": {"waiting": {"reason": "ImagePullBackOff"}},
                }
            ]
        },
    }
    events_json = {
        "items": [
            {"type": "Normal", "message": "Scheduled pod to node"},
            {"type": "Warning", "message": "Old warning ignored"},
            {"type": "Warning", "message": "Failed to pull image from 10.20.30.40"},
            {"type": "Warning", "message": "Registry auth token=dummy-registry-token"},
            {"type": "Warning", "message": "Back-off pulling image"},
        ]
    }
    calls = []

    def fake_run(*args):
        calls.append(args)
        if args[5:7] == ("get", "pod"):
            return json.dumps(pod_json)
        if args[5:7] == ("get", "events"):
            return json.dumps(events_json)
        if args[5] == "logs":
            raise subprocess.CalledProcessError(1, args)
        raise AssertionError(f"Unexpected command: {args}")

    monkeypatch.setattr(collect, "run", fake_run)

    result = collect.collect(_args())

    assert calls == [
        ("kubectl", "--context", "lab-ctx", "-n", "lab-ns", "get", "pod", "web-pod", "-o", "json"),
        (
            "kubectl",
            "--context",
            "lab-ctx",
            "-n",
            "lab-ns",
            "get",
            "events",
            "--field-selector",
            "involvedObject.uid=pod-uid-1",
            "-o",
            "json",
        ),
        ("kubectl", "--context", "lab-ctx", "-n", "lab-ns", "logs", "web-pod", "-c", "web", "--tail=8", "--since=10m"),
    ]
    _assert_snapshot_shape(result)
    assert result["source"] == "lab-ns/web-pod/web"
    assert result["restarts"] == 0
    assert "ImagePullBackOff" in result["message"]
    assert "Back-off pulling image" in result["message"]
    assert "Scheduled pod" not in result["message"]
    assert "Old warning ignored" not in result["message"]
    assert "dummy-registry-token" not in result["message"]
    assert "[redacted]" in result["message"]
    assert "10.20.30.40" not in result["message"]
    assert "[ip]" in result["message"]


def test_waiting_pod_logs_timeout_retains_reason_and_events(monkeypatch):
    pod_json = {
        "metadata": {"uid": "pod-uid-timeout"},
        "status": {
            "containerStatuses": [
                {
                    "name": "web",
                    "restartCount": 0,
                    "state": {"waiting": {"reason": "ImagePullBackOff"}},
                }
            ]
        },
    }
    events_json = {
        "items": [{"type": "Warning", "message": "Image pull timed out"}]
    }

    def fake_run(*args):
        if args[5:7] == ("get", "pod"):
            return json.dumps(pod_json)
        if args[5:7] == ("get", "events"):
            return json.dumps(events_json)
        if args[5] == "logs":
            raise subprocess.TimeoutExpired(args, 20)
        raise AssertionError(f"Unexpected command: {args}")

    monkeypatch.setattr(collect, "run", fake_run)

    result = collect.collect(_args())

    _assert_snapshot_shape(result)
    assert result["restarts"] == 0
    assert "ImagePullBackOff" in result["message"]
    assert "Image pull timed out" in result["message"]


def test_restarted_container_requests_previous_logs_and_retains_last_reason(monkeypatch):
    pod_json = {
        "metadata": {"uid": "pod-uid-oom"},
        "status": {
            "containerStatuses": [
                {
                    "name": "web",
                    "restartCount": 3,
                    "state": {"waiting": {"reason": "CrashLoopBackOff"}},
                    "lastState": {"terminated": {"reason": "OOMKilled", "exitCode": 137}},
                }
            ]
        },
    }
    events_json = {
        "items": [{"type": "Warning", "message": "Back-off restarting failed container"}]
    }
    calls = []

    def fake_run(*args):
        calls.append(args)
        if args[5:7] == ("get", "pod"):
            return json.dumps(pod_json)
        if args[5:7] == ("get", "events"):
            return json.dumps(events_json)
        if args[5] == "logs":
            return "allocating buffer\nAuthorization: Bearer dummy-bearer-xyz"
        raise AssertionError(f"Unexpected command: {args}")

    monkeypatch.setattr(collect, "run", fake_run)

    result = collect.collect(_args(cpu=30.0, memory=98.0, disk=50.0))

    assert calls[-1] == (
        "kubectl",
        "--context",
        "lab-ctx",
        "-n",
        "lab-ns",
        "logs",
        "web-pod",
        "-c",
        "web",
        "--tail=8",
        "--since=10m",
        "--previous",
    )
    _assert_snapshot_shape(result)
    assert result["restarts"] == 3
    assert "CrashLoopBackOff" in result["message"]
    assert "OOMKilled" in result["message"]
    assert "Back-off restarting failed container" in result["message"]
    assert "allocating buffer" in result["message"]
    assert "dummy-bearer-xyz" not in result["message"]
    assert "[redacted]" in result["message"]


def test_missing_container_status_raises_controlled_error(monkeypatch):
    for pod_json in (
        {"metadata": {"uid": "u1"}, "status": {}},
        {"metadata": {"uid": "u1"}, "status": {"containerStatuses": []}},
        {"metadata": {"uid": "u1"}},
    ):
        monkeypatch.setattr(collect, "run", lambda *a, payload=pod_json: json.dumps(payload))
        with pytest.raises(SystemExit, match="Missing container status"):
            collect.collect(_args())


def test_unknown_container_raises_controlled_error(monkeypatch):
    pod_json = {
        "metadata": {"uid": "u2"},
        "status": {
            "containerStatuses": [
                {"name": "sidecar", "restartCount": 0, "state": {"running": {}}}
            ]
        },
    }
    monkeypatch.setattr(collect, "run", lambda *a: json.dumps(pod_json))
    with pytest.raises(SystemExit, match="Unknown container 'web'"):
        collect.collect(_args())


def test_missing_measurements_rejected_and_numeric_zero_preserved(monkeypatch):
    for field in ("cpu", "memory", "disk"):
        with pytest.raises(SystemExit):
            collect.collect(_args(**{field: None}))

    for bad_value in (-0.1, 100.1, float("nan"), float("inf"), True):
        with pytest.raises(SystemExit):
            collect.collect(_args(cpu=bad_value))

    missing_restarts_pod = {
        "metadata": {"uid": "u3"},
        "status": {"containerStatuses": [{"name": "web", "state": {"running": {}}}]},
    }
    monkeypatch.setattr(collect, "run", lambda *a: json.dumps(missing_restarts_pod))
    with pytest.raises(SystemExit, match="restarts"):
        collect.collect(_args())

    zero_pod = {
        "metadata": {"uid": "u4"},
        "status": {"containerStatuses": [{"name": "web", "restartCount": 0, "state": {"running": {}}}]},
    }

    def fake_run(*args):
        if args[5:7] == ("get", "pod"):
            return json.dumps(zero_pod)
        if args[5:7] == ("get", "events"):
            return json.dumps({"items": []})
        if args[5] == "logs":
            return ""
        raise AssertionError(f"Unexpected command: {args}")

    monkeypatch.setattr(collect, "run", fake_run)
    result = collect.collect(_args(cpu=0, memory=0.0, disk=0))
    _assert_snapshot_shape(result)
    assert result["cpu"] == 0
    assert result["memory"] == 0.0
    assert result["disk"] == 0
    assert result["restarts"] == 0
    assert result["message"] == "no event"


def test_linux_host_path_compatible_and_masks_tokens(monkeypatch):
    calls = []

    def fake_run(*args):
        calls.append(args)
        return "\n".join(
            [
                json.dumps({"MESSAGE": "api_key=dummy-host-key"}),
                json.dumps({"MESSAGE": "disk warning on root"}),
            ]
        )

    monkeypatch.setattr(collect, "run", fake_run)
    monkeypatch.setattr(collect.psutil, "cpu_percent", lambda _interval: 0.0)
    monkeypatch.setattr(collect.psutil, "virtual_memory", lambda: SimpleNamespace(percent=55.5))
    monkeypatch.setattr(collect.psutil, "disk_usage", lambda _path: SimpleNamespace(percent=70.0))

    result = collect.collect(SimpleNamespace(pod=None, restarts=0))

    assert calls == [
        ("journalctl", "--no-pager", "-o", "json", "-p", "warning", "-n", "8", "--since=-10min")
    ]
    _assert_snapshot_shape(result)
    assert result["source"] == "linux-host"
    assert result["cpu"] == 0.0
    assert result["memory"] == 55.5
    assert result["disk"] == 70.0
    assert result["restarts"] == 0
    assert "disk warning on root" in result["message"]
    assert "dummy-host-key" not in result["message"]
    assert "[redacted]" in result["message"]

    with pytest.raises(SystemExit):
        collect.collect(SimpleNamespace(pod=None, restarts=-1))


def test_invalid_resource_names_rejected_before_kubectl(monkeypatch):
    def fail_if_called(*args):
        raise AssertionError(f"run should not be called: {args}")

    monkeypatch.setattr(collect, "run", fail_if_called)
    for field in ("pod", "namespace", "container", "context"):
        with pytest.raises(SystemExit):
            collect.collect(_args(**{field: "../bad"}))


def test_restarts_and_source_length_boundaries(monkeypatch):
    # Reject source > 120 chars before calling kubectl.
    monkeypatch.setattr(collect, "run", lambda *a: (_ for _ in ()).throw(AssertionError("run should not be called")))
    with pytest.raises(SystemExit, match="120"):
        collect.collect(_args(namespace="n" * 40, pod="p" * 40, container="c" * 39))  # 40 + 1 + 40 + 1 + 39 = 121

    # Accept exact 120-char source and exact 1,000,000 restarts.
    exact_pod = {
        "metadata": {"uid": "u-limit"},
        "status": {"containerStatuses": [{"name": "c" * 38, "restartCount": 1_000_000, "state": {"running": {}}}]},
    }

    def fake_run_exact(*args):
        if args[5:7] == ("get", "pod"):
            return json.dumps(exact_pod)
        if args[5:7] == ("get", "events"):
            return json.dumps({"items": []})
        if args[5] == "logs":
            return "last log line"
        raise AssertionError(f"Unexpected command: {args}")

    monkeypatch.setattr(collect, "run", fake_run_exact)
    result = collect.collect(_args(namespace="n" * 40, pod="p" * 40, container="c" * 38))  # 40+1+40+1+38 = 120
    _assert_snapshot_shape(result)
    assert len(result["source"]) == 120
    assert result["restarts"] == 1_000_000

    # Reject 1,000,001 restarts on Kubernetes path.
    over_pod = {
        "metadata": {"uid": "u-over"},
        "status": {"containerStatuses": [{"name": "web", "restartCount": 1_000_001, "state": {"running": {}}}]},
    }
    monkeypatch.setattr(collect, "run", lambda *a: json.dumps(over_pod))
    with pytest.raises(SystemExit, match="1000000"):
        collect.collect(_args())

    # Accept 1,000,000 and reject 1,000,001 restarts on Linux path.
    monkeypatch.setattr(collect, "run", lambda *a: "")
    monkeypatch.setattr(collect.psutil, "cpu_percent", lambda _interval: 10.0)
    monkeypatch.setattr(collect.psutil, "virtual_memory", lambda: SimpleNamespace(percent=20.0))
    monkeypatch.setattr(collect.psutil, "disk_usage", lambda _path: SimpleNamespace(percent=30.0))

    linux_ok = collect.collect(SimpleNamespace(pod=None, restarts=1_000_000))
    _assert_snapshot_shape(linux_ok)
    assert linux_ok["restarts"] == 1_000_000

    with pytest.raises(SystemExit, match="1000000"):
        collect.collect(SimpleNamespace(pod=None, restarts=1_000_001))


def test_collect_auto_metrics_kubernetes_and_detailed_separation(monkeypatch):
    pod_json = {
        "metadata": {"uid": "uid-auto-1"},
        "spec": {
            "nodeName": "kind-lab-worker",
            "containers": [
                {
                    "name": "web",
                    "resources": {
                        "limits": {
                            "cpu": "200m",
                            "memory": "64Mi",
                            "ephemeral-storage": "16Mi",
                        }
                    },
                }
            ],
        },
        "status": {
            "phase": "Running",
            "containerStatuses": [{"name": "web", "restartCount": 1, "state": {"running": {}}, "lastState": {"terminated": {"reason": "OOMKilled", "exitCode": 137}}}],
        },
    }
    metrics_json = {
        "containers": [{"name": "web", "usage": {"cpu": "150000000n", "memory": "48Mi"}}]
    }
    def fake_run(*args):
        if args[3:5] == ("get", "--raw") and "/apis/metrics.k8s.io/" in args[5]:
            return json.dumps(metrics_json)
        if args[5:7] == ("top", "pod"):
            return "web-pod web 150m 48Mi"
        if args[5:7] == ("get", "pod"):
            return json.dumps(pod_json)
        if args[5:7] == ("get", "events"):
            return json.dumps({"items": [{"type": "Warning", "message": "BackOff"}]})
        if args[5] == "logs" and "--previous" in args:
            return "previous oom line"
        if args[5] == "logs":
            return "current startup line"
        raise AssertionError(f"Unexpected command: {args}")

    monkeypatch.setattr(collect, "run", fake_run)

    req_args = _args(cpu=None, memory=None, disk=None, auto_metrics=True)
    snap = collect.collect(req_args)
    _assert_auto_snapshot_shape(snap)
    assert snap["cpu"] == 75.0
    assert snap["memory"] == 75.0
    assert snap["disk"] is None
    assert snap["restarts"] == 1
    assert "current startup line" in snap["message"]
    assert "previous oom line" in snap["message"]

    from collectors.kubernetes_collector import collect_kubernetes
    detailed = collect_kubernetes(context=req_args.context, namespace=req_args.namespace, pod=req_args.pod,
                                  container=req_args.container, auto_metrics=True, runner=fake_run)
    for field in ("cpu", "memory", "disk", "restarts", "source"):
        assert detailed["snapshot"][field] == snap[field]
    assert detailed["snapshot_ready"] is True
    assert detailed["details"]["metrics"]["source"] == "metrics-api"
    assert detailed["details"]["logs"]["current"] == "current startup line"
    assert detailed["details"]["logs"]["previous"] == "previous oom line"


def test_collect_auto_metrics_never_fabricates_when_unavailable(monkeypatch):
    pod_json = {
        "metadata": {"uid": "uid-no-metrics"},
        "spec": {"containers": [{"name": "web", "resources": {"limits": {"cpu": "100m", "memory": "32Mi"}}}]},
        "status": {"containerStatuses": [{"name": "web", "restartCount": 0, "state": {"waiting": {"reason": "ImagePullBackOff"}}}]},
    }

    def fake_run(*args):
        if args[3:5] == ("get", "--raw") or (len(args) > 5 and args[5] == "top"):
            raise subprocess.CalledProcessError(1, args)
        if args[5:7] == ("get", "pod"):
            return json.dumps(pod_json)
        if args[5:7] == ("get", "events"):
            return json.dumps({"items": [{"type": "Warning", "message": "ErrImagePull"}]})
        if args[5] == "logs":
            raise subprocess.CalledProcessError(1, args)
        raise AssertionError(f"Unexpected command: {args}")

    monkeypatch.setattr(collect, "run", fake_run)
    args = _args(cpu=None, memory=None, disk=None, auto_metrics=True)

    from collectors.kubernetes_collector import collect_kubernetes
    detailed = collect_kubernetes(context=args.context, namespace=args.namespace, pod=args.pod,
                                  container=args.container, auto_metrics=True, runner=fake_run)
    assert detailed["snapshot_ready"] is True
    assert detailed["snapshot"]["disk"] is None
    assert detailed["details"]["metrics"]["cpu_percent"] is None
    assert detailed["details"]["metrics"]["memory_percent"] is None
    assert detailed["details"]["metrics"]["disk_percent"] is None
    assert "ImagePullBackOff" in detailed["details"]["masked_message"]

    snap = collect.collect(args)
    assert all(snap[name] is None for name in ("cpu", "memory", "disk"))
    assert "ImagePullBackOff" in snap["message"]


ALLOWED_DETAILS_KEYS = {"pod_phase", "disk_free_bytes", "failed_services", "metric_notes"}


def _assert_auto_snapshot_shape(snapshot):
    assert set(snapshot.keys()) <= EXPECTED_KEYS | {"details"}
    assert EXPECTED_KEYS <= set(snapshot.keys())
    assert isinstance(snapshot["source"], str) and snapshot["source"]
    assert isinstance(snapshot["message"], str) and snapshot["message"]
    for metric in ("cpu", "memory", "disk"):
        val = snapshot[metric]
        if val is not None:
            assert not isinstance(val, bool)
            assert isinstance(val, (int, float))
            assert 0 <= val <= 100
    restarts = snapshot["restarts"]
    assert not isinstance(restarts, bool)
    assert isinstance(restarts, int)
    assert 0 <= restarts <= 1_000_000
    if "details" in snapshot:
        details = snapshot["details"]
        assert isinstance(details, dict)
        assert set(details.keys()) <= ALLOWED_DETAILS_KEYS
        if "pod_phase" in details:
            assert isinstance(details["pod_phase"], str) and details["pod_phase"]
        if "disk_free_bytes" in details:
            assert not isinstance(details["disk_free_bytes"], bool)
            assert isinstance(details["disk_free_bytes"], int)
            assert details["disk_free_bytes"] >= 0
        if "failed_services" in details:
            assert isinstance(details["failed_services"], list)
            assert all(isinstance(s, str) for s in details["failed_services"])
        if "metric_notes" in details:
            assert isinstance(details["metric_notes"], list)
            assert all(isinstance(n, str) and n for n in details["metric_notes"])


def test_unit_parsers_cover_k8s_cpu_and_memory_units():
    from decimal import Decimal
    from collectors.units import parse_cpu_cores, parse_memory_bytes

    assert parse_cpu_cores("1") == Decimal("1")
    assert parse_cpu_cores("0.5") == Decimal("0.5")
    assert parse_cpu_cores("250m") == Decimal("0.250")
    assert parse_cpu_cores("500000u") == Decimal("0.500000")
    assert parse_cpu_cores("250000000n") == Decimal("0.250000000")
    assert parse_cpu_cores("0m") == Decimal("0")
    assert parse_cpu_cores(0) == Decimal("0")
    for bad_cpu in ("<unknown>", "", "-100m", "128Mi", True, float("nan"), None):
        assert parse_cpu_cores(bad_cpu) is None

    assert parse_memory_bytes("1024") == Decimal(1024)
    assert parse_memory_bytes("1Ki") == Decimal(1024)
    assert parse_memory_bytes("256Mi") == Decimal(256 * 1024**2)
    assert parse_memory_bytes("1Gi") == Decimal(1024**3)
    assert parse_memory_bytes("2GiB") == Decimal(2 * 1024**3)
    assert parse_memory_bytes("500M") == Decimal(500 * 1000**2)
    assert parse_memory_bytes("1G") == Decimal(1000**3)
    assert parse_memory_bytes("1000k") == Decimal(1000 * 1000)
    assert parse_memory_bytes("0Mi") == Decimal(0)
    for bad_mem in ("<unknown>", "", "-128Mi", "100m", True, float("inf"), None):
        assert parse_memory_bytes(bad_mem) is None


def test_k8s_auto_metrics_computes_percentages_and_phase_with_multi_containers(monkeypatch):
    pod_json = {
        "metadata": {"uid": "uid-auto-1"},
        "spec": {
            "containers": [
                {"name": "sidecar", "resources": {"limits": {"cpu": "100m", "memory": "64Mi"}}},
                {"name": "web", "resources": {"limits": {"cpu": "500m", "memory": "1Gi"}}},
            ]
        },
        "status": {
            "phase": "Running",
            "containerStatuses": [
                {"name": "sidecar", "restartCount": 0, "state": {"running": {}}},
                {"name": "web", "restartCount": 0, "state": {"running": {}}},
            ],
        },
    }
    top_output = "\n".join(
        [
            "POD       NAME      CPU(cores)   MEMORY(bytes)",
            "web-pod   sidecar   50m          32Mi",
            "web-pod   web       250m         512Mi",
        ]
    )
    calls = []

    def fake_run(*args):
        calls.append(args)
        if args[5:7] == ("get", "pod"):
            return json.dumps(pod_json)
        if args[5:7] == ("get", "events"):
            return json.dumps({"items": [{"type": "Warning", "message": "High latency observed"}]})
        if args[5] == "logs":
            return "serving requests"
        if args[5:7] == ("top", "pod"):
            return top_output
        raise AssertionError(f"Unexpected command: {args}")

    monkeypatch.setattr(collect, "run", fake_run)

    result = collect.collect(
        _args(cpu=None, memory=None, disk=None, auto_metrics=True)
    )

    assert calls == [
        ("kubectl", "--context", "lab-ctx", "-n", "lab-ns", "get", "pod", "web-pod", "-o", "json"),
        (
            "kubectl",
            "--context",
            "lab-ctx",
            "-n",
            "lab-ns",
            "get",
            "events",
            "--field-selector",
            "involvedObject.uid=uid-auto-1",
            "-o",
            "json",
        ),
        ("kubectl", "--context", "lab-ctx", "-n", "lab-ns", "logs", "web-pod", "-c", "web", "--tail=8", "--since=10m"),
        ("kubectl", "--context", "lab-ctx", "-n", "lab-ns", "top", "pod", "web-pod", "--containers"),
    ]
    _assert_auto_snapshot_shape(result)
    assert result["cpu"] == 50.0
    assert result["memory"] == 50.0
    assert result["disk"] is None
    assert result["details"]["pod_phase"] == "Running"
    assert any("disk" in note.lower() for note in result["details"]["metric_notes"])
    assert "phase=Running" in result["message"]
    assert "High latency observed" in result["message"]
    assert "serving requests" in result["message"]


def test_k8s_auto_metrics_manual_overrides_and_zero_preserved(monkeypatch):
    pod_json = {
        "metadata": {"uid": "uid-override"},
        "spec": {
            "containers": [
                {"name": "web", "resources": {"limits": {"cpu": "2", "memory": "256Mi"}}}
            ]
        },
        "status": {
            "phase": "Running",
            "containerStatuses": [{"name": "web", "restartCount": 0, "state": {"running": {}}}],
        },
    }
    top_output = "POD NAME CPU(cores) MEMORY(bytes)\nweb-pod web 500m 0Mi\n"
    calls = []

    def fake_run(*args):
        calls.append(args)
        if args[5:7] == ("get", "pod"):
            return json.dumps(pod_json)
        if args[5:7] == ("get", "events"):
            return json.dumps({"items": []})
        if args[5] == "logs":
            return ""
        if args[5:7] == ("top", "pod"):
            return top_output
        raise AssertionError(f"Unexpected command: {args}")

    monkeypatch.setattr(collect, "run", fake_run)

    # Partial override: manual cpu=12.5 overrides top 500m/2=25.0; memory auto-computes 0.0.
    partial = collect.collect(_args(cpu=12.5, memory=None, disk=None, auto_metrics=True))
    _assert_auto_snapshot_shape(partial)
    assert partial["cpu"] == 12.5
    assert partial["memory"] == 0.0
    assert partial["disk"] is None
    assert any(c[5:7] == ("top", "pod") for c in calls)

    # Full override: kubectl top is not called at all.
    calls.clear()
    full = collect.collect(_args(cpu=0, memory=40.0, disk=55.0, auto_metrics=True))
    _assert_auto_snapshot_shape(full)
    assert full["cpu"] == 0
    assert full["memory"] == 40.0
    assert full["disk"] == 55.0
    assert not any(c[5:7] == ("top", "pod") for c in calls)
    assert full["details"] == {"pod_phase": "Running"}

    # Out-of-range manual override in auto mode becomes None without dropping evidence.
    bad_override = collect.collect(_args(cpu=150.0, memory=40.0, disk=55.0, auto_metrics=True))
    _assert_auto_snapshot_shape(bad_override)
    assert bad_override["cpu"] is None
    assert bad_override["memory"] == 40.0
    assert bad_override["disk"] == 55.0
    assert any("manual cpu" in n for n in bad_override["details"]["metric_notes"])


def test_k8s_auto_metrics_missing_limits_top_failure_and_no_clamping(monkeypatch):
    # Case 1: requests present, limits missing -> must NOT fall back to requests.
    pod_requests_only = {
        "metadata": {"uid": "uid-nolimit"},
        "spec": {
            "containers": [
                {"name": "web", "resources": {"requests": {"cpu": "100m", "memory": "128Mi"}}}
            ]
        },
        "status": {
            "phase": "Pending",
            "containerStatuses": [
                {"name": "web", "restartCount": 0, "state": {"waiting": {"reason": "ImagePullBackOff"}}}
            ],
        },
    }

    def fake_run_nolimit(*args):
        if args[5:7] == ("get", "pod"):
            return json.dumps(pod_requests_only)
        if args[5:7] == ("get", "events"):
            return json.dumps({"items": [{"type": "Warning", "message": "Back-off pulling image"}]})
        if args[5] == "logs":
            raise subprocess.CalledProcessError(1, args)
        if args[5:7] == ("top", "pod"):
            return "POD NAME CPU(cores) MEMORY(bytes)\nweb-pod web 50m 64Mi\n"
        raise AssertionError(f"Unexpected command: {args}")

    monkeypatch.setattr(collect, "run", fake_run_nolimit)
    res_nolimit = collect.collect(_args(cpu=None, memory=None, disk=None, auto_metrics=True))
    _assert_auto_snapshot_shape(res_nolimit)
    assert res_nolimit["cpu"] is None
    assert res_nolimit["memory"] is None
    assert res_nolimit["disk"] is None
    assert res_nolimit["details"]["pod_phase"] == "Pending"
    assert "ImagePullBackOff" in res_nolimit["message"]
    assert "Back-off pulling image" in res_nolimit["message"]

    # Case 2: kubectl top fails -> pod evidence retained, metrics None.
    pod_with_limits = {
        "metadata": {"uid": "uid-topfail"},
        "spec": {
            "containers": [
                {"name": "web", "resources": {"limits": {"cpu": "500m", "memory": "256Mi"}}}
            ]
        },
        "status": {
            "phase": "Running",
            "containerStatuses": [{"name": "web", "restartCount": 1, "state": {"running": {}}}],
        },
    }

    def fake_run_topfail(*args):
        if args[5:7] == ("get", "pod"):
            return json.dumps(pod_with_limits)
        if args[5:7] == ("get", "events"):
            return json.dumps({"items": [{"type": "Warning", "message": "Readiness probe failed"}]})
        if args[5] == "logs":
            return "current line" if "--previous" not in args else "previous line"
        if args[5:7] == ("top", "pod"):
            raise subprocess.CalledProcessError(1, args)
        raise AssertionError(f"Unexpected command: {args}")

    monkeypatch.setattr(collect, "run", fake_run_topfail)
    res_topfail = collect.collect(_args(cpu=None, memory=None, disk=None, auto_metrics=True))
    _assert_auto_snapshot_shape(res_topfail)
    assert res_topfail["cpu"] is None
    assert res_topfail["memory"] is None
    assert res_topfail["disk"] is None
    assert "Readiness probe failed" in res_topfail["message"]
    assert "current line" in res_topfail["message"]
    assert "previous line" in res_topfail["message"]
    assert any("kubectl top unavailable" in n for n in res_topfail["details"]["metric_notes"])

    # Case 3: usage exceeds limits (150% CPU, 117% memory) -> NOT clamped to 100; returns None.
    def fake_run_over(*args):
        if args[5:7] == ("get", "pod"):
            return json.dumps(pod_with_limits)
        if args[5:7] == ("get", "events"):
            return json.dumps({"items": []})
        if args[5] == "logs":
            return "throttled"
        if args[5:7] == ("top", "pod"):
            return "POD NAME CPU(cores) MEMORY(bytes)\nweb-pod web 750m 300Mi\n"
        raise AssertionError(f"Unexpected command: {args}")

    monkeypatch.setattr(collect, "run", fake_run_over)
    res_over = collect.collect(_args(cpu=None, memory=None, disk=None, auto_metrics=True))
    _assert_auto_snapshot_shape(res_over)
    assert res_over["cpu"] is None
    assert res_over["memory"] is None
    assert res_over["disk"] is None
    assert "throttled" in res_over["message"]
    notes_joined = " ".join(res_over["details"]["metric_notes"])
    assert "150.0%" in notes_joined
    assert "117.19%" in notes_joined


def test_k8s_auto_metrics_requests_current_and_previous_logs_on_restarts(monkeypatch):
    pod_json = {
        "metadata": {"uid": "uid-restarts"},
        "spec": {
            "containers": [
                {"name": "web", "resources": {"limits": {"cpu": "1", "memory": "512Mi"}}}
            ]
        },
        "status": {
            "phase": "Running",
            "containerStatuses": [
                {
                    "name": "web",
                    "restartCount": 4,
                    "state": {"waiting": {"reason": "CrashLoopBackOff"}},
                    "lastState": {"terminated": {"reason": "OOMKilled"}},
                }
            ],
        },
    }
    calls = []

    def fake_run(*args):
        calls.append(args)
        if args[5:7] == ("get", "pod"):
            return json.dumps(pod_json)
        if args[5:7] == ("get", "events"):
            return json.dumps({"items": [{"type": "Warning", "message": "Back-off restarting failed container"}]})
        if args[5] == "logs":
            if "--previous" in args:
                return "previous oom log password=dummy-pass"
            return "current startup log"
        if args[5:7] == ("top", "pod"):
            return "POD NAME CPU(cores) MEMORY(bytes)\nweb-pod web 250000000n 256Mi\n"
        raise AssertionError(f"Unexpected command: {args}")

    monkeypatch.setattr(collect, "run", fake_run)
    result = collect.collect(_args(cpu=None, memory=None, disk=None, auto_metrics=True))

    log_calls = [c for c in calls if c[5] == "logs"]
    assert log_calls == [
        ("kubectl", "--context", "lab-ctx", "-n", "lab-ns", "logs", "web-pod", "-c", "web", "--tail=8", "--since=10m"),
        ("kubectl", "--context", "lab-ctx", "-n", "lab-ns", "logs", "web-pod", "-c", "web", "--tail=8", "--since=10m", "--previous"),
    ]
    _assert_auto_snapshot_shape(result)
    assert result["cpu"] == 25.0
    assert result["memory"] == 50.0
    assert result["restarts"] == 4
    assert result["details"]["pod_phase"] == "Running"
    assert "CrashLoopBackOff" in result["message"]
    assert "OOMKilled" in result["message"]
    assert "phase=Running" in result["message"]
    assert "current startup log" in result["message"]
    assert "previous oom log" in result["message"]
    assert "dummy-pass" not in result["message"]
    assert "[redacted]" in result["message"]


def test_k8s_auto_metrics_partial_top_and_partial_log_failures(monkeypatch):
    pod_json = {
        "metadata": {"uid": "uid-partial"},
        "spec": {
            "containers": [
                {"name": "web", "resources": {"limits": {"cpu": "500m", "memory": "256Mi"}}}
            ]
        },
        "status": {
            "phase": "Running",
            "containerStatuses": [
                {
                    "name": "web",
                    "restartCount": 2,
                    "state": {"waiting": {"reason": "CrashLoopBackOff"}},
                    "lastState": {"terminated": {"reason": "Error"}},
                }
            ],
        },
    }

    # Current logs time out, previous logs succeed; top CPU is <unknown>, memory is 128Mi -> 50.0%.
    def fake_run_partial(*args):
        if args[5:7] == ("get", "pod"):
            return json.dumps(pod_json)
        if args[5:7] == ("get", "events"):
            return json.dumps({"items": [{"type": "Warning", "message": "Probe failed"}]})
        if args[5] == "logs":
            if "--previous" not in args:
                raise subprocess.TimeoutExpired(args, 20)
            return "last crash trace"
        if args[5:7] == ("top", "pod"):
            return "POD NAME CPU(cores) MEMORY(bytes)\nweb-pod web <unknown> 128Mi\n"
        raise AssertionError(f"Unexpected command: {args}")

    monkeypatch.setattr(collect, "run", fake_run_partial)
    res = collect.collect(_args(cpu=None, memory=None, disk=None, auto_metrics=True))
    _assert_auto_snapshot_shape(res)
    assert res["cpu"] is None
    assert res["memory"] == 50.0
    assert res["disk"] is None
    assert "last crash trace" in res["message"]
    assert "CrashLoopBackOff" in res["message"]
    assert any("cpu usage unavailable" in n for n in res["details"]["metric_notes"])

    # Container missing from kubectl top output -> cpu=None, memory=None, evidence retained.
    def fake_run_missing_row(*args):
        if args[5:7] == ("get", "pod"):
            return json.dumps(pod_json)
        if args[5:7] == ("get", "events"):
            return json.dumps({"items": []})
        if args[5] == "logs":
            return "current ok" if "--previous" not in args else ""
        if args[5:7] == ("top", "pod"):
            return "POD NAME CPU(cores) MEMORY(bytes)\nweb-pod sidecar 10m 32Mi\n"
        raise AssertionError(f"Unexpected command: {args}")

    monkeypatch.setattr(collect, "run", fake_run_missing_row)
    res_missing = collect.collect(_args(cpu=None, memory=None, disk=None, auto_metrics=True))
    _assert_auto_snapshot_shape(res_missing)
    assert res_missing["cpu"] is None
    assert res_missing["memory"] is None
    assert res_missing["disk"] is None
    assert "current ok" in res_missing["message"]
    assert any("missing from kubectl top" in n for n in res_missing["details"]["metric_notes"])


def test_linux_details_flag_and_graceful_systemctl_failure(monkeypatch):
    calls = []

    def fake_run(*args):
        calls.append(args)
        if args[0] == "journalctl":
            return json.dumps({"MESSAGE": "service degraded"})
        if args[0] == "systemctl":
            return "\n".join(
                [
                    "nginx.service                loaded failed failed High performance web server",
                    "● worker.service             loaded failed failed Background worker",
                    "nginx.service                loaded failed failed Duplicate ignored",
                ]
            )
        raise AssertionError(f"Unexpected command: {args}")

    monkeypatch.setattr(collect, "run", fake_run)
    monkeypatch.setattr(collect.psutil, "cpu_percent", lambda _interval: 15.0)
    monkeypatch.setattr(collect.psutil, "virtual_memory", lambda: SimpleNamespace(percent=45.0))
    monkeypatch.setattr(collect.psutil, "disk_usage", lambda _path: SimpleNamespace(percent=60.0, free=987654321))

    result = collect.collect(SimpleNamespace(pod=None, restarts=2, details=True))
    assert calls == [
        ("journalctl", "--no-pager", "-o", "json", "-p", "warning", "-n", "8", "--since=-10min"),
        ("systemctl", "list-units", "--type=service", "--state=failed", "--no-legend", "--no-pager", "--plain"),
    ]
    _assert_auto_snapshot_shape(result)
    assert result["details"] == {
        "disk_free_bytes": 987654321,
        "failed_services": ["nginx.service", "worker.service"],
    }

    # Empty failed services -> failed_services: []
    monkeypatch.setattr(
        collect,
        "run",
        lambda *a: "" if a[0] == "systemctl" else json.dumps({"MESSAGE": "ok"}),
    )
    empty_svc = collect.collect(SimpleNamespace(pod=None, restarts=0, details=True))
    _assert_auto_snapshot_shape(empty_svc)
    assert empty_svc["details"]["failed_services"] == []

    # systemctl failure -> snapshot still returned with metric_notes
    def fake_run_sys_fail(*args):
        if args[0] == "journalctl":
            return json.dumps({"MESSAGE": "disk alert"})
        if args[0] == "systemctl":
            raise subprocess.CalledProcessError(1, args)
        raise AssertionError(f"Unexpected command: {args}")

    monkeypatch.setattr(collect, "run", fake_run_sys_fail)
    monkeypatch.setattr(collect.psutil, "disk_usage", lambda _path: SimpleNamespace(percent=88.0))
    degraded = collect.collect(SimpleNamespace(pod=None, restarts=0, details=True))
    _assert_auto_snapshot_shape(degraded)
    assert degraded["disk"] == 88.0
    assert "failed_services" not in degraded["details"]
    assert "disk_free_bytes" not in degraded["details"]
    assert len(degraded["details"]["metric_notes"]) == 2

