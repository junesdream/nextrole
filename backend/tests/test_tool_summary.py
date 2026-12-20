"""summarize_tool_result: one plain-English line per tool call in the chat (pure function, no API calls)."""
import pytest

from nextrole.integrations.github_issues import IssueDraft
from nextrole.resilience import tool_error
from nextrole.tools.cv_skills import ExtractedSkills
from nextrole.tools.esco_mapping import EscoMapping, SkillMatch
from nextrole.tools.job_search import JobHit, JobSearchResult
from nextrole.tools.occupation import OccupationRequirements
from nextrole.tools.skill_gap import SkillGap
from nextrole.ui.tool_summary import (
    ERROR_PREVIEW_CHARS,
    error_preview,
    result_display,
    summarize_tool_result,
)

LABEL = "Web and multimedia developers"


def hit(ad_id: int | None, source: str = "JobSet") -> JobHit:
    url = "https://www.arbeitnow.com/jobs/x" if source == "Arbeitnow" else None
    return JobHit(ad_id=ad_id, esco_label=LABEL, score=0.4, snippet="...", source=source, url=url)


def test_extract_skills_counts_skills():
    result = ExtractedSkills(skills=[f"skill {i}" for i in range(12)]).model_dump()
    assert summarize_tool_result("extract_skills", result) == "→ 12 skills found"


def test_extract_skills_singular():
    assert summarize_tool_result("extract_skills", {"skills": ["Python"]}) == "→ 1 skill found"


def test_map_to_esco_counts_matched_skills():
    result = EscoMapping(matches=[
        SkillMatch(cv_skill="Python", esco_skill="Python", distance=0.1, matched=True),
        SkillMatch(cv_skill="SQL", esco_skill="SQL", distance=0.3, matched=True),
        SkillMatch(cv_skill="FastAPI", esco_skill="FastAPI", distance=0.9, matched=False),
    ]).model_dump()
    assert summarize_tool_result("map_to_esco", result) == "→ 2 of 3 skills mapped to ESCO"


def test_occupation_names_occupation_and_required_skills():
    result = OccupationRequirements(
        query="Junior Web Developer", occupation=LABEL, esco_id=2513, match_score=0.6, ad_count=85,
        required=["JavaScript", "use markup languages", "web programming"], optional=["PHP"], votes={LABEL: 12},
    ).model_dump()
    assert summarize_tool_result("get_occupation_requirements", result) == f"→ {LABEL} · 3 required skills"


def test_skill_gap_counts_missing_and_present_skills():
    gap = SkillGap(have=["python"], missing=["javascript", "css", "html"], optional_missing=["php"]).model_dump()
    result = {**gap, "coverage": []}  # as the agent tool returns it
    assert summarize_tool_result("compute_skill_gap", result) == "→ 3 missing skills, 1 skill you already have"


@pytest.mark.parametrize("tool", ["search_job_postings", "search_knowledge"])
def test_searches_count_job_ads(tool):
    result = JobSearchResult(query="Web developer", hits=[hit(i) for i in range(5)]).model_dump()
    assert summarize_tool_result(tool, result) == "→ 5 job ads retrieved"


def test_search_names_live_ads():
    result = JobSearchResult(query="Web developer", hits=[hit(1), hit(None, "Arbeitnow")]).model_dump()
    assert summarize_tool_result("search_job_postings", result) == "→ 2 job ads retrieved (1 live)"


def test_search_without_hits():
    assert summarize_tool_result("search_knowledge", {"plan": {}, "hits": []}) == "→ 0 job ads retrieved"


def test_remember_preference_saved_and_not_saved():
    saved = {"saved": True, "key": "answer_length", "value": "short"}
    assert summarize_tool_result("remember_preference", saved) == "→ saved answer_length"
    guest = {"saved": False, "error": "Not logged in"}
    assert summarize_tool_result("remember_preference", guest) == "→ not saved: Not logged in"


def test_issue_draft_says_it_is_not_created():
    result = IssueDraft(skill="javascript", title="Learn JavaScript", body="...").model_dump()
    assert summarize_tool_result("propose_github_issue", result) == "→ issue drafted: Learn JavaScript (not created yet)"


def test_tool_error_shows_the_reason():
    result = tool_error("map_to_esco", "no result within 30 s (timeout)", retryable=True)
    assert summarize_tool_result("map_to_esco", result) == "→ failed: no result within 30 s (timeout)"


def test_missing_result():
    assert summarize_tool_result("extract_skills", None) == "→ no result"


# --- Fallback ---

def test_unknown_tool_gets_the_generic_line():
    assert summarize_tool_result("some_new_tool", {"anything": 1}) == "→ result received"


@pytest.mark.parametrize("result", [{"unexpected": "shape"}, {"skills": None}, "plain text", ["a", "b"]])
def test_unexpected_result_shape_gets_the_generic_line(result):
    assert summarize_tool_result("extract_skills", result) == "→ result received"


# --- Error text instead of JSON (e.g. invalid tool arguments) ---

INVOCATION_ERROR = (
    "Error invoking tool 'compare_with_job_ad' with kwargs {'ad_text': '...'} with error:\n"
    " user_skills: Field required\n Please fix the error and try again."
)


def test_error_text_is_shown_as_error_not_json():
    assert result_display(INVOCATION_ERROR) == "error"


@pytest.mark.parametrize("result", [{"skills": []}, ["a"], None, tool_error("x", "boom", retryable=False)])
def test_json_results_are_shown_as_json(result):
    assert result_display(result) == "json"


def test_other_text_is_shown_as_plain_text():
    assert result_display("plain text") == "text"


def test_error_text_summary_says_failed():
    assert summarize_tool_result("compare_with_job_ad", INVOCATION_ERROR) == (
        "→ failed: the tool call was rejected (see Result)"
    )


def test_long_error_is_shortened():
    long_error = INVOCATION_ERROR.replace("'...'", "'" + "Wir suchen eine:n Developer. " * 100 + "'")
    preview, shortened = error_preview(long_error)
    assert shortened
    assert len(preview) <= ERROR_PREVIEW_CHARS
    assert preview.startswith("Error invoking tool 'compare_with_job_ad'")
    assert preview.endswith("…")


def test_short_error_is_shown_in_full():
    assert error_preview(INVOCATION_ERROR) == (INVOCATION_ERROR, False)
