from unittest.mock import Mock

from streamlit.testing.v1 import AppTest

from triage import assistant


def test_chat_sources_and_abstention():
    for query, key in [("What does OOMKilled mean?", "memory"),
                       ("Why is permission denied?", "permission"),
                       ("Why is my pod in CrashLoopBackOff?", "crash")]:
        result = assistant.respond(query, generate=False)
        assert result["source"]["category"] == key
        assert result["source"]["url"].startswith("https://")
    assert "source" not in assistant.respond("football scores", generate=False)
    assert assistant.respond("What next?", previous="disk", generate=False)["source"]["id"] == "disk"


def test_chat_incident_redaction_and_fallback(monkeypatch):
    model = Mock(side_effect=ValueError)
    monkeypatch.setattr(assistant, "draft", model)
    result = assistant.respond("What should I check first for this error?", "OOMKilled memory limit token=abcd")
    assert result["offline"] and result["source"]["id"] == "memory"
    assert "abcd" not in str(model.call_args)


def test_chat_workflow(monkeypatch):
    monkeypatch.setenv("NO_OLLAMA", "1")
    app = AppTest.from_string("from triage.chat_ui import chat\nchat('OOMKilled memory limit', 'sample error')")
    app.run(timeout=45)
    app.chat_input[0].set_value("What does OOMKilled mean?").run(timeout=45)
    assert not app.exception
    assert len(app.chat_message) == 2
    assert any("kubernetes.io" in m.value for m in app.markdown)
    app.button(key="clear_rag").click().run(timeout=45)
    assert not app.chat_message
