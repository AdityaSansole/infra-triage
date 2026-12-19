"""Capture an existing lab workload. No apply, delete or cluster configuration changes."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from infrastructure.run_lab_scenarios import LAB_NAMESPACE, SCENARIO_TARGETS, ensure_disposable_context
from collectors.kubernetes_collector import collect_kubernetes

LABELS = ("normal", "crash", "image", "memory", "cpu", "network", "disk", "permission")


def matches(label, observation, endpoints_empty=False):
    snap, details = observation["snapshot"], observation["details"]
    status = details["container_status"]
    logs = details["logs"]
    message = " ".join(str(logs.get(k) or "") for k in ("current", "previous")).lower()
    if label == "normal":
        return bool(status.get("ready") and snap["restarts"] == 0 and "health check passed" in message)
    if label == "crash":
        return (status.get("waiting_reason") == "CrashLoopBackOff" and snap["restarts"] > 0
                and status.get("termination_exit_code") == 1 and "missing config" in message)
    if label == "image":
        return status.get("waiting_reason") == "ImagePullBackOff" and any(
            "nonexistent-triage-tag-404" in e["message"] for e in details["events"])
    if label == "memory":
        return status.get("termination_reason") == "OOMKilled"
    if label == "cpu":
        metrics = details["metrics"]
        return ("saturation loop" in message and metrics["cpu_denominator"] == "container_limit"
                and metrics["cpu_millicores"] is not None and metrics["cpu_millicores"] >= 80)
    if label == "network":
        return endpoints_empty and "no ready endpoints" in message
    if label == "disk":
        return "no space left on device" in message
    if label == "permission":
        return "permission denied" in message and "secret.conf" in message
    return False


def capture(context, scenario, disk=None):
    ensure_disposable_context(context)
    pod, container = SCENARIO_TARGETS[scenario]
    label = LABELS[int(scenario[:2])]
    cmd = ["kubectl", "--context", context, "-n", LAB_NAMESPACE]

    def get(*args):
        return json.loads(subprocess.check_output([*cmd, "get", *args, "-o", "json"], timeout=25))

    info = get("pod", pod)
    uid = info["metadata"]["uid"]
    observation = collect_kubernetes(context=context, namespace=LAB_NAMESPACE, pod=pod,
                                     container=container, auto_metrics=True, disk=disk)
    empty = False
    if label == "network":
        slices = get("endpointslices", "-l", "kubernetes.io/service-name=triage-broken-svc")["items"]
        backend = get("pod", "triage-net-backend")
        service = get("service", "triage-broken-svc")
        mismatch = any(backend["metadata"]["labels"].get(k) != v
                       for k, v in service["spec"]["selector"].items())
        empty = bool(slices and mismatch and backend["status"]["containerStatuses"][0]["ready"]
                     and not any(s.get("endpoints") for s in slices))
    if get("pod", pod)["metadata"]["uid"] != uid:
        raise SystemExit("Pod changed during collection. Repeat capture.")
    run_id = uuid4().hex
    record = dict(run_id=run_id, observed_utc=datetime.now(timezone.utc).isoformat(),
                  scenario=scenario, pod_uid=uid, expected=label, matches=matches(label, observation, empty),
                  endpoint_mismatch=empty, observation=observation)
    folder = ROOT / "private" / "phase3b" / "captures"
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / f"{run_id}.json").open("x", encoding="utf8") as handle:
        json.dump(record, handle, indent=2)
    snapshot = observation["snapshot"]
    print(json.dumps(dict(run_id=run_id, scenario=scenario, matches=record["matches"],
                          metrics={k: snapshot[k] for k in ("cpu", "memory", "disk", "restarts")})))
    return record["matches"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--context", required=True)
    parser.add_argument("--scenario", choices=SCENARIO_TARGETS, required=True)
    parser.add_argument("--disk", type=float, help="Measured percentage for the relevant mount")
    args = parser.parse_args()
    sys.exit(0 if capture(args.context, args.scenario, args.disk) else 2)
