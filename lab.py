"""Print a bounded Kubernetes lab manifest as JSON. Never contacts a cluster."""
import argparse
import json

NAMESPACE = "infra-triage-lab"
SCENARIOS = {
    "crash": "raise SystemExit('demo startup configuration missing')",
    "image": "print('image unexpectedly available')",
    "memory": "buf = bytearray(96 * 1024 * 1024)",
    "cpu": """import time
print('starting bounded CPU load', flush=True)
end = time.monotonic() + 60
while time.monotonic() < end:
    pass
""",
    "network": """import http.server
class Probe(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'healthy')
http.server.HTTPServer(('0.0.0.0', 8080), Probe).serve_forever()
""",
    "disk": """with open('/scratch/demo', 'wb') as out:
    out.write(b'x' * (2 * 1024 * 1024))
""",
    "permission": """from pathlib import Path
fixture = Path('/scratch/private-demo')
fixture.write_text('fixture')
fixture.chmod(0)
fixture.read_text()
""",
}


def manifest(name):
    metadata = {"name": "triage-" + name, "namespace": NAMESPACE}
    image = "python:3.12-alpine" if name != "image" else "python:infra-triage-absent-demo-tag"
    container = dict(name="app", image=image, command=["python", "-B", "-c", SCENARIOS[name]],
                     resources={"requests": {"cpu": "10m", "memory": "16Mi"},
                                "limits": {"cpu": "200m", "memory": "64Mi"}},
                     securityContext={"allowPrivilegeEscalation": False, "readOnlyRootFilesystem": True,
                                      "capabilities": {"drop": ["ALL"]}})
    spec = dict(containers=[container], activeDeadlineSeconds=300, terminationGracePeriodSeconds=2,
                restartPolicy="Always" if name == "crash" else "Never",
                automountServiceAccountToken=False,
                securityContext={"runAsNonRoot": True, "runAsUser": 10001, "fsGroup": 10001,
                                 "seccompProfile": {"type": "RuntimeDefault"}})
    if name in ("disk", "permission"):
        spec["volumes"] = [{"name": "scratch", "emptyDir": {"medium": "Memory", "sizeLimit": "1Mi"}}]
        container["volumeMounts"] = [{"name": "scratch", "mountPath": "/scratch"}]
    items = [dict(apiVersion="v1", kind="Pod", metadata=dict(metadata, labels={"app": name}), spec=spec)]
    if name == "network":
        items.append(dict(apiVersion="v1", kind="Service", metadata=metadata,
                          spec={"selector": {"app": "intentional-mismatch"},
                                "ports": [{"port": 80, "targetPort": 8080}]}))
    return {"apiVersion": "v1", "kind": "List", "items": items}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", choices=SCENARIOS)
    print(json.dumps(manifest(parser.parse_args().scenario), indent=2))
