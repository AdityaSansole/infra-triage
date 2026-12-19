import json
from unittest.mock import Mock

import pytest
from triage import engine


def test_two_sources_per_family():
    assert len(engine.NOTES) == 14
    for label in ("network", "permission", "disk", "cpu", "crash", "image", "memory"):
        assert len({d["url"] for d in engine.NOTES.values() if d["category"] == label}) == 2


def test_specific_retrieval():
    doc, score = engine.Search().rank("traversal search permission on a parent directory")[0]
    assert doc["id"] == "permission.path" and score > 0


@pytest.mark.parametrize("line", [
    "access_token=example", "refresh-token: example", ' "client_secret": "example"',
    "Bearer example", "api_key=example", "Authorization: Bearer example", "password:\n  example",
])
def test_mask_keeps_next_event(line):
    cleaned = engine.clean(line + "\nOOMKilled")
    assert "example" not in cleaned
    assert cleaned.endswith("[redacted] OOMKilled")


@pytest.mark.parametrize("value", [
    None, [], {"diagnosis": "a", "check": "b", "citation": "disk"},
    {"diagnosis": " ", "citation": "memory"},
    {"citation": "memory"},
])
def test_invalid_draft(monkeypatch, value):
    response = Mock()
    response.json.return_value = {"response": json.dumps(value)}
    monkeypatch.setattr(engine.httpx, "post", lambda *a, **kw: response)
    with pytest.raises(ValueError):
        engine.draft({}, engine.NOTES["memory"])


def test_valid_draft(monkeypatch):
    response = Mock()
    expected = dict(diagnosis="Possible pressure", check="Check peak", citation="memory")
    response.json.return_value = {"response": json.dumps(dict(expected, extra="ignored"))}
    monkeypatch.setattr(engine.httpx, "post", lambda *a, **kw: response)
    assert engine.draft({}, engine.NOTES["memory"]) == dict(expected, check=engine.NOTES["memory"]["check"])
