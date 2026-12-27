"""users.reset_session: only the per-session limits and the model survive a logout."""
from nextrole import users

# Session keys that hold one user's data (profile, chat, results, caches, memory widgets, API key)
USER_DATA_KEYS = [
    "cv_text", "target_role", "messages", "analysis", "learning_plan", "analysis_cache", "plan_cache",
    "context7_proposals", "remember_cv", "memory_value_note", "user_api_key",
]


def test_reset_session_keeps_only_per_session_limits():
    state = {key: "x" for key in USER_DATA_KEYS} | {
        "user_id": 1, "username": "alice", "usage": "tracker", "request_times": [1.0], "auth_times": [2.0],
        "model": "openai/gpt-5-mini", "language": "Deutsch", "c7_title_1:Java_/x": "My link",
    }
    removed = users.reset_session(state)
    assert set(state) == users.SESSION_KEEP
    assert "cv_text" in removed and "user_id" in removed and "c7_title_1:Java_/x" in removed
