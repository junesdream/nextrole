"""Chat Retry in the full app: the retry uses the current failure simulator setting (no API calls)."""
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage
from streamlit.testing.v1 import AppTest

from nextrole import agent, config
from nextrole.evaluation.failure_check import FakeChatModel
from nextrole.tools.esco_mapping import EscoMapping

APP = str(Path(__file__).resolve().parents[1] / "src" / "nextrole" / "app.py")


def map_call(i: int) -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": "map_to_esco", "args": {"skills": ["Python"]}, "id": f"c{i}"}])


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DEV_MODE", True)
    monkeypatch.setattr(config, "USERS_DB", tmp_path / "users.db")
    # Each turn: the coach calls map_to_esco, then answers
    model = FakeChatModel(messages=iter([
        map_call(1), AIMessage(content="First answer."), map_call(2), AIMessage(content="Second answer."),
    ]))
    monkeypatch.setattr(agent, "get_llm", lambda model_id=None: model)
    calls = []
    monkeypatch.setattr(agent, "_map_to_esco", lambda skills: calls.append(skills) or EscoMapping(matches=[]))

    at = AppTest.from_file(APP, default_timeout=60)
    at.session_state["user_api_key"] = "test-key"  # the app needs a key; the fake model never uses it
    at.session_state["cv_text"] = "Python, SQL"
    at.session_state["target_role"] = "Web developer"
    at.run()
    at.switch_page("ui/chat.py").run()
    assert not at.exception, at.exception
    return at, calls


def retry_buttons(at: AppTest) -> list:
    return [b for b in at.button if b.label == "Retry"]


def test_first_retry_uses_the_current_simulator_setting(app):
    at, calls = app
    at.sidebar.selectbox(key="sim_kind").set_value("tool_unavailable").run()
    at.sidebar.selectbox(key="sim_tool").set_value("map_to_esco").run()

    at.chat_input[0].set_value("What am I missing?").run()
    assert [w.value for w in at.warning] == [
        "Incomplete: map_to_esco failed (ToolUnavailableError: map_to_esco is unavailable (simulated))"
    ]
    assert calls == []  # the simulated failure stopped the tool

    # Switch the simulator off, then the FIRST retry must already run the tool
    at.sidebar.selectbox(key="sim_kind").set_value("none").run()
    retry_buttons(at)[0].click().run()
    assert not at.exception, at.exception

    messages = at.session_state["messages"]
    assert [m["content"] for m in messages] == ["What am I missing?", "First answer.", "What am I missing?", "Second answer."]
    assert calls == [["Python"]]  # the tool ran in the retry
    assert all(c["result"].get("status") != "error" for c in messages[-1]["tool_calls"])
    assert retry_buttons(at) == []  # the new answer is complete
