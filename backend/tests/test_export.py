"""Unit tests for the export functions (no API calls)."""
import csv
import io
import json

import pytest

from nextrole.analysis import AnalysisResult
from nextrole.export import (
    chat_to_json,
    chat_to_markdown,
    plan_to_csv,
    plan_to_json,
    plan_to_pdf,
)
from nextrole.tools.cv_skills import ExtractedSkills
from nextrole.tools.esco_mapping import EscoMapping
from nextrole.tools.job_search import JobHit, JobSearchResult
from nextrole.tools.learning_plan import LearningPlan, PlanStep
from nextrole.tools.occupation import OccupationRequirements
from nextrole.tools.skill_coverage import SkillCoverage
from nextrole.tools.skill_gap import SkillGap

ROLE = "Web developer"

MESSAGES = [
    {"role": "user", "content": "What am I missing?"},
    {
        "role": "assistant",
        "content": "You need JavaScript (ad 883).",
        "tool_calls": [{"id": "1", "name": "search_job_postings", "args": {"role": ROLE}, "result": {"hits": []}}],
    },
    {"role": "user", "content": "Welche Kurse? Ünïcödé → ok"},
]


@pytest.fixture
def plan() -> LearningPlan:
    return LearningPlan(
        summary="Learn JavaScript first – then HTML “and” CSS → web basics.",
        steps=[
            PlanStep(skill="JavaScript", why="In ad 883", action="Build a to-do app", duration_weeks=4,
                     evidence_ad_ids=[883],
                     resources=[{"title": "MDN → JS", "url": "https://context7.com/mdn/content", "library": "MDN"}]),
            PlanStep(skill="HTML, CSS", why='Uses "quotes", commas', action="Style a page", duration_weeks=2,
                     evidence_ad_ids=[]),
        ],
    )


@pytest.fixture
def analysis() -> AnalysisResult:
    return AnalysisResult(
        target_role=ROLE,
        extracted=ExtractedSkills(skills=["Python"]),
        mapping=EscoMapping(matches=[]),
        occupation=OccupationRequirements(
            query=ROLE, occupation="Web and multimedia developers", esco_id=2513, match_score=0.8,
            ad_count=100, required=["JavaScript"], optional=[], votes={"Web and multimedia developers": 16},
        ),
        coverage=SkillCoverage(covered=[]),
        gap=SkillGap(have=[], missing=["javascript"], optional_missing=[]),
        jobs=JobSearchResult(query=ROLE, hits=[
            JobHit(ad_id=883, esco_label="Web and multimedia developers", score=0.3, snippet="We need JS…"),
        ]),
        step_durations={},
    )


def test_chat_json_is_valid_and_contains_all_messages():
    data = json.loads(chat_to_json(MESSAGES, ROLE))
    assert data["target_role"] == ROLE
    assert data["date"]
    assert [m["content"] for m in data["messages"]] == [m["content"] for m in MESSAGES]


def test_chat_markdown_contains_role_and_messages():
    md = chat_to_markdown(MESSAGES, ROLE)
    assert ROLE in md
    for m in MESSAGES:
        assert m["content"] in md
    assert "search_job_postings" in md


def test_plan_csv_has_one_row_per_step(plan):
    rows = list(csv.DictReader(io.StringIO(plan_to_csv(plan, ROLE))))
    assert len(rows) == len(plan.steps)
    assert rows[0]["target_role"] == ROLE
    # Commas and quotes inside a field must not split the row
    assert rows[1]["skill"] == "HTML, CSS"


def test_plan_json_is_valid(plan, analysis):
    data = json.loads(plan_to_json(plan, analysis))
    assert data["target_role"] == ROLE
    assert len(data["steps"]) == len(plan.steps)
    assert data["steps"][0]["resources"][0]["url"] == "https://context7.com/mdn/content"


def test_plan_pdf_starts_with_pdf_header(plan, analysis):
    # Plan contains non-Latin-1 characters (→, “ ”, …); the PDF must still be created
    assert plan_to_pdf(plan, analysis).startswith(b"%PDF")
