import json
import pytest
from infrastructure.lab import SCENARIOS, manifest


@pytest.mark.parametrize("name", ["crash", "image", "memory", "cpu", "network", "disk", "permission"])
def test_scenario(name):
    items = json.loads(json.dumps(manifest(name)))["items"]
    assert all(item["metadata"]["namespace"] == "infra-triage-lab" for item in items)
    pod = items[0]
    spec = pod["spec"]
    app = spec["containers"][0]
    assert spec["activeDeadlineSeconds"] <= 300
    assert not spec["automountServiceAccountToken"]
    assert spec["securityContext"]["runAsNonRoot"]
    assert app["resources"]["limits"] == {"cpu": "200m", "memory": "64Mi"}
    assert app["securityContext"]["readOnlyRootFilesystem"]
    assert app["command"][-1] == SCENARIOS[name]
    compile(app["command"][-1], name, "exec")
    if name == "disk":
        assert spec["volumes"][0]["emptyDir"] == {"medium": "Memory", "sizeLimit": "1Mi"}
    if name == "network":
        assert items[1]["spec"]["selector"] != pod["metadata"]["labels"]
    if name == "crash":
        assert spec["restartPolicy"] == "Always"
