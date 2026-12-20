"""Chat "Sources": each hit shows the label of its own score kind (vector distance or hybrid RRF score); no API calls."""
from pathlib import Path

import pytest
from langchain_core.documents import Document
from langchain_core.messages import AIMessage
from streamlit.testing.v1 import AppTest

from nextrole import agent, config
from nextrole.evaluation.failure_check import FakeChatModel
from nextrole.rag.query_translation import QueryPlan
from nextrole.tools.job_search import JobHit, JobSearchResult

APP = str(Path(__file__).resolve().parents[1] / "src" / "nextrole" / "app.py")
LABEL = "Web and multimedia developers"


@pytest.fixture
def chat(tmp_path, monkeypatch) -> AppTest:
    """Chat page; the fake coach calls search_knowledge (hybrid) and search_job_postings (vector) once."""
    monkeypatch.setattr(config, "USERS_DB", tmp_path / "users.db")
    monkeypatch.setattr(config, "USE_HYBRID_FOR_KNOWLEDGE", True)
    monkeypatch.setattr(config, "USE_HYBRID_FOR_ANALYSIS", False)
    model = FakeChatModel(messages=iter([
        AIMessage(content="", tool_calls=[
            {"name": "search_knowledge", "args": {"question": "Web developer skills"}, "id": "c1"},
            {"name": "search_job_postings", "args": {"role": "Web developer"}, "id": "c2"},
        ]),
        AIMessage(content="See ad 7 and ad 8."),
    ]))
    monkeypatch.setattr(agent, "get_llm", lambda model_id=None: model)
    plan = QueryPlan(language="en", english_query="Web developer skills", variants=[])
    hybrid_doc = Document(page_content="Hybrid hit text", metadata={"ad_id": 7, "esco_label": LABEL})
    monkeypatch.setattr(agent, "multi_query_search", lambda *args, **kwargs: (plan, [(hybrid_doc, 0.0328)]))
    monkeypatch.setattr(agent, "_search_job_postings", lambda *args: JobSearchResult(
        query="Web developer", hits=[JobHit(ad_id=8, esco_label=LABEL, score=0.41, snippet="Vector hit text")],
    ))

    at = AppTest.from_file(APP, default_timeout=60)
    at.session_state["user_api_key"] = "test-key"  # the app needs a key; the fake model never uses it
    at.session_state["cv_text"] = "Python, SQL"
    at.session_state["target_role"] = "Web developer"
    at.run()
    at.switch_page("ui/chat.py").run()
    assert not at.exception, at.exception
    return at


def source_line(at: AppTest, ad_id: int) -> str:
    return next(m.value for m in at.markdown if m.value.startswith(f"**JobSet** · Ad {ad_id} "))


def test_hybrid_and_vector_hits_show_their_own_score_label(chat):
    chat.chat_input[0].set_value("Which skills do I need for a Junior Web Developer?").run()
    assert not chat.exception, chat.exception

    hybrid = source_line(chat, 7)  # search_knowledge
    assert hybrid.endswith("relevance score (higher = better) 0.033")
    assert "distance" not in hybrid

    vector = source_line(chat, 8)  # search_job_postings
    assert vector.endswith("distance (lower = closer) 0.410")
    assert "relevance" not in vector
