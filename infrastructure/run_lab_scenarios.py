"""Safe runner and manifest validator for disposable local Kubernetes lab scenarios."""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from collectors.common import parse_bytes, parse_cpu_millicores

K8S_DIR = PROJECT_ROOT / "kubernetes"
SCENARIOS_DIR = K8S_DIR / "scenarios"
LAB_NAMESPACE = "infra-triage-lab"

SCENARIO_TARGETS = {
    "00-healthy-control": ("triage-healthy-control", "app"),
    "01-crashloopbackoff": ("triage-crashloop", "app"),
    "02-imagepullbackoff": ("triage-imagepull", "app"),
    "03-oomkilled": ("triage-oomkilled", "app"),
    "04-high-cpu": ("triage-high-cpu", "app"),
    "05-service-connectivity": ("triage-net-client", "probe"),
    "06-disk-exhaustion": ("triage-disk-full", "writer"),
    "07-permission-error": ("triage-permission-denied", "reader"),
}

_SAFE_LAB_CONTEXT_RE = re.compile(r"^(kind-[\w.-]+|minikube[\w.-]*|k3d-[\w.-]+|docker-desktop|rancher-desktop|colima|microk8s)$")
_FORBIDDEN_CONTEXT_RE = re.compile(r"(prod|production|eks|gke|aks|openshift|rosa|aro)", re.IGNORECASE)


def ensure_disposable_context(context: str, allow_custom: bool = False) -> str:
    """Reject production/cloud contexts so lab scenarios never run on real clusters."""
    if not context or not isinstance(context, str):
        raise SystemExit("A Kubernetes context name is required.")
    if _FORBIDDEN_CONTEXT_RE.search(context):
        raise SystemExit(f"Refusing to run lab operations against protected context '{context}'.")
    if not allow_custom and not _SAFE_LAB_CONTEXT_RE.fullmatch(context):
        raise SystemExit(
            f"Context '{context}' is not a recognized local disposable lab context "
            "(expected kind-*, minikube*, k3d-*, docker-desktop, rancher-desktop, colima, microk8s). "
            "Pass --allow-custom-lab-context only if verified disposable."
        )
    return context


def _strip_yaml_quotes(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]
    return value


def parse_manifest_documents(text: str) -> list[dict[str, Any]]:
    """Lightweight deterministic parser for lab Kubernetes YAML documents (no external deps)."""
    docs: list[dict[str, Any]] = []
    for raw_doc in re.split(r"(?m)^---\s*$", text):
        lines = [
            ln for ln in raw_doc.splitlines()
            if ln.strip() and not ln.lstrip().startswith("#")
        ]
        if not lines:
            continue
        doc: dict[str, Any] = {
            "kind": None,
            "apiVersion": None,
            "name": None,
            "namespace": None,
            "privileged_true": False,
            "host_path": False,
            "host_network": False,
            "active_deadline_seconds": None,
            "container_limits": [],
        }
        in_metadata = False
        in_limits = False
        limits_indent = 0
        current_limits: dict[str, str] | None = None

        for line in lines:
            indent = len(line) - len(line.lstrip(" "))
            stripped = line.strip()

            if indent == 0 and stripped.startswith("kind:"):
                doc["kind"] = _strip_yaml_quotes(stripped.split(":", 1)[1])
            elif indent == 0 and stripped.startswith("apiVersion:"):
                doc["apiVersion"] = _strip_yaml_quotes(stripped.split(":", 1)[1])

            if indent == 0:
                in_metadata = stripped == "metadata:"
            elif in_metadata and indent == 2:
                if stripped.startswith("name:"):
                    doc["name"] = _strip_yaml_quotes(stripped.split(":", 1)[1])
                elif stripped.startswith("namespace:"):
                    doc["namespace"] = _strip_yaml_quotes(stripped.split(":", 1)[1])
                elif not stripped.startswith(("labels:", "annotations:")):
                    in_metadata = False

            if stripped == "privileged: true":
                doc["privileged_true"] = True
            if stripped.startswith("hostPath:"):
                doc["host_path"] = True
            if stripped == "hostNetwork: true":
                doc["host_network"] = True
            if stripped.startswith("activeDeadlineSeconds:"):
                val = _strip_yaml_quotes(stripped.split(":", 1)[1])
                if val.isdigit():
                    doc["active_deadline_seconds"] = int(val)

            if stripped == "limits:":
                in_limits = True
                limits_indent = indent
                current_limits = {}
                doc["container_limits"].append(current_limits)
            elif in_limits:
                if indent <= limits_indent:
                    in_limits = False
                    current_limits = None
                elif ":" in stripped and current_limits is not None:
                    k, v = stripped.split(":", 1)
                    current_limits[k.strip()] = _strip_yaml_quotes(v)

        docs.append(doc)
    return docs


def validate_all_manifests() -> list[str]:
    """Validate namespace isolation, resource bounds, and security settings across all lab YAML files."""
    errors: list[str] = []
    quota_file = K8S_DIR / "namespace-quota.yaml"
    if not quota_file.exists():
        errors.append(f"Missing {quota_file}")
    else:
        quota_docs = parse_manifest_documents(quota_file.read_text(encoding="utf-8"))
        kinds = {d["kind"] for d in quota_docs}
        for required_kind in ("Namespace", "ResourceQuota", "LimitRange"):
            if required_kind not in kinds:
                errors.append(f"namespace-quota.yaml missing {required_kind}")

    for scenario_key in SCENARIO_TARGETS:
        path = SCENARIOS_DIR / f"{scenario_key}.yaml"
        if not path.exists():
            errors.append(f"Missing scenario manifest: {path.name}")
            continue
        docs = parse_manifest_documents(path.read_text(encoding="utf-8"))
        if not docs:
            errors.append(f"Empty manifest: {path.name}")
            continue
        for doc in docs:
            if doc["namespace"] != LAB_NAMESPACE:
                errors.append(f"{path.name} ({doc['kind']}:{doc['name']}) must use namespace '{LAB_NAMESPACE}'")
            if doc["privileged_true"]:
                errors.append(f"{path.name} must not set privileged: true")
            if doc["host_path"] or doc["host_network"]:
                errors.append(f"{path.name} must not mount hostPath or use hostNetwork")
            if doc["kind"] == "Pod":
                if not 1 <= (doc["active_deadline_seconds"] or 0) <= 300:
                    errors.append(f"{path.name} requires a deadline of 1 to 300 seconds")
                if not doc["container_limits"]:
                    errors.append(f"{path.name} Pod '{doc['name']}' missing resources.limits")
                for lim in doc["container_limits"]:
                    if "cpu" not in lim or "memory" not in lim:
                        errors.append(f"{path.name} Pod '{doc['name']}' limit block missing cpu or memory")
                        continue
                    try:
                        cpu_m = parse_cpu_millicores(lim["cpu"])
                        mem_b = parse_bytes(lim["memory"])
                    except ValueError as exc:
                        errors.append(f"{path.name} invalid limit quantity: {exc}")
                        continue
                    if cpu_m > 250:
                        errors.append(f"{path.name} CPU limit {lim['cpu']} exceeds 250m safety cap")
                    if mem_b > 128 * 1024 * 1024:
                        errors.append(f"{path.name} memory limit {lim['memory']} exceeds 128Mi safety cap")
    return errors


def _run_kubectl(args: list[str]) -> str:
    return subprocess.check_output(["kubectl", *args], text=True, timeout=30).strip()


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate or safely run disposable Kubernetes lab scenarios.")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("validate", help="Validate all Kubernetes lab manifests offline")
    sub.add_parser("list", help="List available scenarios and collector commands")

    for action in ("apply", "collect", "cleanup"):
        p = sub.add_parser(action)
        p.add_argument("--context", required=True, help="Local disposable kubeconfig context")
        p.add_argument("--allow-custom-lab-context", action="store_true")
        if action in ("apply", "collect"):
            p.add_argument("--scenario", required=True, choices=sorted(SCENARIO_TARGETS))

    args = parser.parse_args()

    if args.command == "validate":
        errors = validate_all_manifests()
        if errors:
            for err in errors:
                print(f"ERROR: {err}")
            return 1
        print(f"Validated {len(SCENARIO_TARGETS)} scenario manifests and namespace quota cleanly.")
        return 0

    if args.command == "list":
        for key, (pod, container) in SCENARIO_TARGETS.items():
            print(f"{key}: pod={pod} container={container}")
            print(f"  collect: python collect.py --context kind-lab --namespace {LAB_NAMESPACE} --pod {pod} --container {container} --auto-metrics --details")
        return 0

    ctx = ensure_disposable_context(args.context, allow_custom=args.allow_custom_lab_context)

    if args.command == "apply":
        errors = validate_all_manifests()
        if errors:
            raise SystemExit("\n".join(errors))
        existing = _run_kubectl(["--context", ctx, "get", "namespace", LAB_NAMESPACE,
                                 "--ignore-not-found=true", "-o", "json"])
        if existing:
            labels = json.loads(existing)["metadata"].get("labels", {})
            if labels.get("infra-triage/environment") != "disposable-lab":
                raise SystemExit("Refusing to modify an existing namespace without the disposable lab label.")
        print(_run_kubectl(["--context", ctx, "apply", "-f", str(K8S_DIR / "namespace-quota.yaml")]))
        print(_run_kubectl(["--context", ctx, "apply", "-f", str(SCENARIOS_DIR / f"{args.scenario}.yaml")]))
        return 0

    if args.command == "collect":
        from collectors.kubernetes_collector import collect_kubernetes

        pod, container = SCENARIO_TARGETS[args.scenario]
        result = collect_kubernetes(
            context=ctx,
            namespace=LAB_NAMESPACE,
            pod=pod,
            container=container,
            auto_metrics=True,
        )
        print(json.dumps(result, indent=2))
        return 0

    if args.command == "cleanup":
        print(_run_kubectl(["--context", ctx, "-n", LAB_NAMESPACE, "delete", "pods,services",
                            "-l", "app.kubernetes.io/part-of=infra-triage-lab", "--ignore-not-found=true"]))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
