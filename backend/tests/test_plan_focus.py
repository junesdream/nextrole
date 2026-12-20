"""Focus the learning plan on selected missing skills: selection -> plan input -> plan_cache (no API calls)."""
import csv
import io
import json
from pathlib import Path

import pandas as pd
import pytest
from pydantic import BaseModel
from pypdf import PdfReader
from streamlit.testing.v1 import AppTest

from nextrole import analysis as analysis_module
from nextrole import config
from nextrole.analysis import AnalysisProgress, AnalysisResult, compare_occupation
from nextrole.export import plan_to_csv, plan_to_json, plan_to_pdf
from nextrole.tools import learning_plan
from nextrole.tools.cv_skills import ExtractedSkills
from nextrole.tools.esco_mapping import EscoMapping, SkillMatch
from nextrole.tools.job_search import JobHit, JobSearchResult
from nextrole.tools.learning_plan import (
    MAX_DELIVERABLES,
    MAX_FOCUS_SKILLS,
    MAX_OPTIONAL,
    NO_EVIDENCE,
    LearningPlan,
    PlanStep,
    create_learning_plan,
    focus_key,
    focus_plan_skills,
    overview_rows,
    plan_input,
    selected_skills,
    step_deliverables,
    unplanned_skills,
)
from nextrole.tools.occupation import (
    OccupationRequirements,
    requirements_for_occupation,
)
from nextrole.tools.skill_coverage import SkillCoverage
from nextrole.tools.skill_gap import SkillGap

APP = str(Path(__file__).resolve().parents[1] / "src" / "nextrole" / "app.py")
ROLE = "Web developer"
MISSING = ["javascript", "html", "css", "git"]
OPTIONAL = [f"optional {i}" for i in range(MAX_OPTIONAL + 5)]


def make_analysis(missing: list[str] = MISSING) -> AnalysisResult:
    return AnalysisResult(
        target_role=ROLE,
        extracted=ExtractedSkills(skills=["Python"]),
        mapping=EscoMapping(matches=[]),
        occupation=OccupationRequirements(
            query=ROLE, occupation="Web and multimedia developers", esco_id=2513, match_score=0.8,
            ad_count=100, required=MISSING, optional=OPTIONAL, votes={"Web and multimedia developers": 16},
        ),
        coverage=SkillCoverage(covered=[]),
        gap=SkillGap(have=["python"], missing=missing, optional_missing=OPTIONAL),
        jobs=JobSearchResult(query=ROLE, hits=[
            JobHit(ad_id=883, esco_label="Web and multimedia developers", score=0.3, snippet="We need JS…"),
        ]),
        step_durations={},
    )


# Full ad texts by ad_id (instead of the JobSet CSV): ad 883 mentions every missing skill
AD_TEXTS = {883: "We need JavaScript, HTML, CSS and Git."}


@pytest.fixture(autouse=True)
def ads(monkeypatch) -> dict[int, str]:
    """Ad texts for the evidence check; a test can change them."""
    texts = dict(AD_TEXTS)
    monkeypatch.setattr(learning_plan, "ad_texts", lambda ad_ids: {i: texts[i] for i in ad_ids if i in texts})
    return texts


def fake_plan(skills: list[str]) -> LearningPlan:
    steps = [PlanStep(skill=s, why="ad 883", action="Build", duration_weeks=1, evidence_ad_ids=[883, 999])
             for s in skills]
    return LearningPlan(summary=f"Plan for {', '.join(skills)}", steps=steps)


@pytest.fixture
def llm(monkeypatch):
    """Fake structured LLM call: records the plan input, answers with one step per missing_required skill."""
    inputs: list[dict] = []

    def invoke_structured(schema, messages, run_config, step):
        data = json.loads(messages[-1].content)
        inputs.append(data)
        return fake_plan(data["missing_required"])

    monkeypatch.setattr(learning_plan, "invoke_structured", invoke_structured)
    return inputs


# --- Selection -> plan input ---

def test_selected_rows_give_skills_in_table_order():
    assert selected_skills(MISSING, [2, 0]) == ["javascript", "css"]
    assert selected_skills(MISSING, []) == []


def test_rows_outside_the_table_are_ignored():
    # e.g. a selection left over from a longer list
    assert selected_skills(MISSING, [1, 7]) == ["html"]


def test_focus_key_is_sorted_and_unique():
    assert focus_key(["git", "css", "git"]) == ("css", "git")
    assert focus_key(["css", "git"]) == focus_key(["git", "css"])
    assert focus_key([]) == ()


def test_full_plan_input_is_unchanged():
    data = plan_input(make_analysis())
    assert data["missing_required"] == MISSING
    assert data["missing_nice_to_have"] == OPTIONAL[:MAX_OPTIONAL]
    assert data["have"] == ["python"] and data["job_ads"] == [{"ad_id": 883, "snippet": "We need JS…"}]


def test_focus_keeps_only_selected_skills_in_gap_order():
    data = plan_input(make_analysis(), ("git", "html"))
    assert data["missing_required"] == ["html", "git"]  # priority order of the gap, not of the selection
    assert data["missing_nice_to_have"] == []
    assert data["job_ads"] and data["occupation"] == "Web and multimedia developers"


def test_focus_ignores_skills_that_are_not_missing():
    assert plan_input(make_analysis(), ("css", "python"))["missing_required"] == ["css"]


def test_focus_without_any_missing_skill_is_an_input_error():
    with pytest.raises(ValueError, match="selected skills"):
        plan_input(make_analysis(), ("python",))


def test_create_learning_plan_sends_only_the_focus(llm):
    plan = create_learning_plan(make_analysis(), "English", focus_skills=("css",))
    assert llm[0]["missing_required"] == ["css"] and llm[0]["missing_nice_to_have"] == []
    assert [s.skill for s in plan.steps] == ["css"]
    assert plan.steps[0].evidence_ad_ids == [883]  # made-up ad ids are still dropped


# --- Focused plan: only the selected skills (LLM answers checked in Python) ---

class Recorder:
    """Stands in for the nextrole logger (it does not propagate to pytest's log capture once the app ran)."""

    def __init__(self):
        self.warnings: list[str] = []

    def warning(self, msg, *args, **kwargs):
        self.warnings.append(msg % args)


@pytest.fixture
def answer(monkeypatch):
    """answer(skills): the fake LLM returns one step per given skill name; records the messages it got."""
    calls: list[list] = []

    def set_answer(skills: list[str]) -> list[list]:
        def invoke_structured(schema, messages, run_config, step):
            calls.append(messages)
            return fake_plan(skills)
        monkeypatch.setattr(learning_plan, "invoke_structured", invoke_structured)
        return calls
    return set_answer


@pytest.fixture
def log(monkeypatch) -> Recorder:
    recorder = Recorder()
    monkeypatch.setattr(learning_plan, "logger", recorder)
    return recorder


def skills(plan: LearningPlan) -> list[str]:
    return [step.skill for step in plan.steps]


def test_focused_plan_uses_the_focus_prompt(answer):
    calls = answer(["css"])
    create_learning_plan(make_analysis(), "Français", focus_skills=("css",))
    system = calls[0][0].content
    assert "ONLY for these skills" in system and "Do not translate it" in system
    assert "Translate skill names" not in system  # the full-plan rule
    assert "Français" in system

    create_learning_plan(make_analysis(), "Français")
    assert "Translate skill names" in calls[1][0].content  # the full plan is unchanged


def test_extra_step_is_dropped(answer, log):
    answer(["css", "data visualization", "database testing and CI"])
    plan = create_learning_plan(make_analysis(), "English", focus_skills=("css",))
    assert skills(plan) == ["css"]
    assert log.warnings == [
        "dropped plan step 2 of 3: skill is not one of the selected skills",
        "dropped plan step 3 of 3: skill is not one of the selected skills",
    ]
    assert not any("visualization" in w for w in log.warnings)  # LLM output is not logged


def test_translated_skill_name_is_dropped(answer, log):
    answer(["css (feuilles de style)", "git"])
    plan = create_learning_plan(make_analysis(), "Français", focus_skills=("css", "git"))
    assert skills(plan) == ["git"]
    assert log.warnings == ["dropped plan step 1 of 2: skill is not one of the selected skills"]
    assert unplanned_skills(plan, ["css", "git"]) == ["css"]


def test_case_and_spaces_still_match(answer, log):
    answer(["  CSS ", "Git", "git"])
    plan = create_learning_plan(make_analysis(), "English", focus_skills=("css", "git"))
    assert skills(plan) == ["css", "git"]  # the names exactly as selected
    assert log.warnings == ["dropped plan step 3 of 3: repeats a selected skill"]


def test_missing_skill_is_reported(answer, log):
    answer(["html"])
    plan = create_learning_plan(make_analysis(), "English", focus_skills=("git", "html", "javascript"))
    assert skills(plan) == ["html"] and log.warnings == []
    # In gap priority order
    assert unplanned_skills(plan, focus_plan_skills(make_analysis(), ("git", "html", "javascript"))) == [
        "javascript", "git",
    ]


def test_full_plan_drops_steps_that_are_not_missing_skills(answer, log):
    answer(["javascript", "data visualization"])
    assert skills(create_learning_plan(make_analysis(), "English")) == ["javascript"]
    assert log.warnings == ["dropped plan step 2 of 2: skill is not one of the missing skills"]


def test_full_plan_bracketed_duplicate_gets_the_exact_esco_label(answer, log):
    answer(["Java (java)", "CSS-Gestaltung (CSS)", "Git"])
    plan = create_learning_plan(make_analysis(["java", "css", "git"]), "Deutsch")
    assert skills(plan) == ["java", "css", "git"]  # exactly as in gap.missing
    assert log.warnings == []


def test_ad_without_the_skill_is_not_evidence(answer, ads):
    ads[883] = "We need CSS and a portfolio."
    answer(["css", "git"])  # the fake LLM cites ads 883 and 999 for every step
    plan = create_learning_plan(make_analysis(), "English")
    assert [s.evidence_ad_ids for s in plan.steps] == [[883], []]  # 999 is not a job hit; 883 has no "git"
    assert overview_rows(plan)[1]["Evidence"] == NO_EVIDENCE


def test_only_the_first_six_selected_skills_are_planned():
    missing = [f"skill {i}" for i in range(8)]
    analysis = make_analysis(missing)
    chosen = ("skill 7", "skill 0", "skill 3", "skill 5", "skill 1", "skill 6", "skill 2")
    assert focus_plan_skills(analysis, chosen) == ["skill 0", "skill 1", "skill 2", "skill 3", "skill 5", "skill 6"]
    assert len(plan_input(analysis, chosen)["missing_required"]) == MAX_FOCUS_SKILLS


# --- Page: buttons, plan_cache, errors ---

@pytest.fixture
def page(tmp_path, monkeypatch, llm):
    """Skill gap & plan page with a finished analysis and full plan in the session."""
    monkeypatch.setattr(config, "USERS_DB", tmp_path / "users.db")
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["user_api_key"] = "test-key"  # the app needs a key; the fake LLM never uses it
    at.session_state["cv_text"] = "Python"
    at.session_state["target_role"] = ROLE
    at.run()
    analysis = make_analysis()
    full = fake_plan(MISSING)
    language = at.session_state["language"]
    at.session_state["analysis"] = analysis
    at.session_state["learning_plan"] = full
    at.session_state["analysis_profile"] = ("Python", ROLE, language, at.session_state["model"])
    at.session_state["plan_cache"] = {("Python", ROLE, language, ()): full}
    at.switch_page("ui/plan.py").run()
    assert not at.exception, at.exception
    return at


def button(at: AppTest, label: str):
    return next(b for b in at.button if b.label == label)


def select(at: AppTest, rows: list[int]) -> None:
    at.session_state["missing_select"] = {"selection": {"rows": rows, "columns": [], "cells": []}}
    at.run()


def summary(at: AppTest) -> str:
    return at.session_state["learning_plan"].summary


def test_update_button_is_disabled_without_a_selection(page):
    assert "Select skills to focus your plan on" in [c.value for c in page.caption]
    assert button(page, "Update plan for selected skills").disabled
    assert button(page, "Reset to full plan").disabled  # the full plan is shown


def test_same_selection_makes_only_one_llm_call(page, llm):
    select(page, [3, 2])
    button(page, "Update plan for selected skills").click().run()
    assert summary(page) == "Plan for css, git"
    assert page.session_state["plan_focus"] == ("css", "git")
    assert [d["missing_required"] for d in llm] == [["css", "git"]]

    button(page, "Update plan for selected skills").click().run()
    assert len(llm) == 1  # same selection: from plan_cache

    # Back to the full plan: also from the cache
    button(page, "Reset to full plan").click().run()
    assert summary(page) == "Plan for " + ", ".join(MISSING)
    assert page.session_state["plan_focus"] == () and len(llm) == 1
    assert not page.exception, page.exception


def test_failed_update_keeps_the_plan_and_can_be_retried(page, llm, monkeypatch):
    def unavailable(schema, messages, run_config, step):
        raise RuntimeError("LLM down")

    working = learning_plan.invoke_structured
    monkeypatch.setattr(learning_plan, "invoke_structured", unavailable)
    select(page, [0])
    button(page, "Update plan for selected skills").click().run()

    assert summary(page) == "Plan for " + ", ".join(MISSING)  # old plan unchanged
    assert page.session_state["plan_error"]["retryable"] is True
    assert any("could not be updated" in w.value for w in page.warning)
    assert ("Python", ROLE, page.session_state["language"], ("javascript",)) not in page.session_state["plan_cache"]

    monkeypatch.setattr(learning_plan, "invoke_structured", working)
    button(page, "Retry plan update").click().run()
    assert summary(page) == "Plan for javascript"
    assert page.session_state["plan_error"] is None
    assert not any("could not be updated" in w.value for w in page.warning)


def test_page_names_a_selected_skill_without_step(page, answer):
    answer(["javascript", "data visualization"])  # html left out, one extra skill
    select(page, [0, 1])
    button(page, "Update plan for selected skills").click().run()
    assert [s.skill for s in page.session_state["learning_plan"].steps] == ["javascript"]
    assert "The plan has no step for these selected skills: html" in [w.value for w in page.warning]


def test_page_says_only_six_skills_are_planned(page):
    missing = [f"skill {i}" for i in range(8)]
    page.session_state["analysis"] = make_analysis(missing)
    select(page, [7, 0, 1, 2, 3, 4, 5])
    assert (
        "7 skills selected: only the first 6 (gap priority order) are planned: "
        "skill 0, skill 1, skill 2, skill 3, skill 4, skill 5"
    ) in [c.value for c in page.caption]
    select(page, [0, 1])
    assert not any("are planned" in c.value for c in page.caption)


# --- Structured steps: deliverables, overview table, exports ---

DELIVERABLES = ["GitHub repo with README", "deployed demo page"]


def structured_plan() -> LearningPlan:
    return LearningPlan(summary="Two steps.", steps=[
        PlanStep(skill="javascript", why="ad 918", action="Build a to-do app.", deliverables=DELIVERABLES,
                 duration_weeks=3, evidence_ad_ids=[918, 1020]),
        PlanStep(skill="git", why="Web teams work with Git every day.", action="Use Git daily.", duration_weeks=1,
                 evidence_ad_ids=[]),
    ])


class OldPlanStep(BaseModel):
    """PlanStep as cached before deliverables existed: after a code reload, plan_cache still holds
    instances of the old classes (no deliverables attribute at all)."""

    skill: str
    why: str
    action: str
    duration_weeks: int
    evidence_ad_ids: list[int]
    resources: list[dict] = []


class OldLearningPlan(BaseModel):
    summary: str
    steps: list[OldPlanStep]


def old_plan() -> OldLearningPlan:
    step = OldPlanStep(skill="css", why="ad 883", action="Style a page.", duration_weeks=2, evidence_ad_ids=[883])
    return OldLearningPlan(summary="Old plan.", steps=[step])


def test_deliverables_default_to_an_empty_list():
    step = PlanStep.model_validate(
        {"skill": "css", "why": "ad 883", "action": "Style a page.", "duration_weeks": 2, "evidence_ad_ids": []}
    )
    assert step.deliverables == []


def test_llm_schema_requires_deliverables():
    schema = PlanStep.model_json_schema()
    assert "deliverables" in schema["required"]
    assert "resources" not in schema["properties"]  # still not for the LLM


def test_old_cached_step_has_no_deliverables():
    assert step_deliverables(old_plan().steps[0]) == []
    assert step_deliverables(structured_plan().steps[0]) == DELIVERABLES


def test_deliverables_are_trimmed(monkeypatch):
    items = ["  repo  ", "", "   ", *[f"item {i}" for i in range(6)]]

    def invoke_structured(schema, messages, run_config, step):
        return LearningPlan(summary="s", steps=[PlanStep(
            skill="css", why="w", action="a", deliverables=items, duration_weeks=1, evidence_ad_ids=[])])

    monkeypatch.setattr(learning_plan, "invoke_structured", invoke_structured)
    plan = create_learning_plan(make_analysis(), "English")
    assert plan.steps[0].deliverables == ["repo", "item 0", "item 1", "item 2", "item 3"]
    assert len(plan.steps[0].deliverables) == MAX_DELIVERABLES


def test_prompts_ask_for_deliverables_not_numbered_actions(answer):
    calls = answer(["css"])
    create_learning_plan(make_analysis(), "English")
    create_learning_plan(make_analysis(), "English", focus_skills=("css",))
    for messages in calls:
        system = messages[0].content
        assert "deliverables: 2-5 short items" in system and "ONE short sentence" in system


def test_overview_rows():
    assert overview_rows(structured_plan()) == [
        {"Skill": "javascript", "Weeks": 3, "Evidence": "ad 918, ad 1020"},
        {"Skill": "git", "Weeks": 1, "Evidence": NO_EVIDENCE},
    ]
    assert NO_EVIDENCE == "no supporting ad"


def test_json_export_contains_deliverables():
    data = json.loads(plan_to_json(structured_plan(), make_analysis()))
    assert data["steps"][0]["deliverables"] == DELIVERABLES
    assert data["steps"][1]["deliverables"] == []


def test_csv_export_contains_deliverables():
    rows = list(csv.DictReader(io.StringIO(plan_to_csv(structured_plan(), ROLE))))
    assert rows[0]["deliverables"] == "GitHub repo with README;deployed demo page"
    assert rows[1]["deliverables"] == ""


def test_pdf_export_contains_deliverables():
    reader = PdfReader(io.BytesIO(plan_to_pdf(structured_plan(), make_analysis())))
    text = "\n".join(page.extract_text() for page in reader.pages)
    assert "Deliverables:" in text
    assert "- GitHub repo with README" in text and "- deployed demo page" in text


def test_exports_of_an_old_cached_plan_do_not_crash():
    plan, analysis = old_plan(), make_analysis()
    assert json.loads(plan_to_json(plan, analysis))["steps"][0]["deliverables"] == []
    assert next(iter(csv.DictReader(io.StringIO(plan_to_csv(plan, ROLE)))))["deliverables"] == ""
    assert plan_to_pdf(plan, analysis).startswith(b"%PDF")


def test_page_shows_overview_and_deliverables(page):
    page.session_state["learning_plan"] = structured_plan()
    page.run()
    assert not page.exception, page.exception
    overview = next(df.value for df in page.dataframe if list(df.value.columns) == ["Skill", "Weeks", "Evidence"])
    assert overview.to_dict("records") == overview_rows(structured_plan())
    markdown = [m.value for m in page.markdown]
    assert "**Deliverables:**\n- GitHub repo with README\n- deployed demo page" in markdown
    captions = [c.value for c in page.caption]
    assert "Evidence: ad 918, ad 1020" in captions and f"Evidence: {NO_EVIDENCE}" in captions


def test_page_shows_an_old_cached_plan(page):
    page.session_state["learning_plan"] = old_plan()
    page.run()
    assert not page.exception, page.exception
    assert not any(m.value.startswith("**Deliverables:**") for m in page.markdown)


# --- Full plan: "N of M missing skills" caption ---

def coverage_captions(at: AppTest) -> list[str]:
    return [c.value for c in at.caption if c.value.startswith("This plan covers")]


def show_plan(at: AppTest, plan: LearningPlan, focus: tuple[str, ...] = ()) -> None:
    at.session_state["learning_plan"] = plan
    at.session_state["plan_focus"] = focus
    at.run()
    assert not at.exception, at.exception


def test_full_plan_names_the_skills_it_does_not_cover(page):
    show_plan(page, fake_plan(["html", "javascript"]))
    assert coverage_captions(page) == [
        ("This plan covers 2 of 4 missing skills (max. 6 steps). Not planned: css, git. "
        "Select them in the Missing table to plan them.")
    ]


def test_translated_step_names_count_as_planned(page):
    # Full plan in another language: "Translated name (ESCO name)"
    show_plan(page, fake_plan(["JavaScript (javascript)", "HTML (html)", "Feuilles de style (CSS)"]))
    assert coverage_captions(page) == [
        ("This plan covers 3 of 4 missing skills (max. 6 steps). Not planned: git. "
        "Select them in the Missing table to plan them.")
    ]


def test_no_coverage_caption_when_every_missing_skill_is_planned(page):
    show_plan(page, fake_plan(["git", *MISSING, "nice to have skill"]))
    assert coverage_captions(page) == []


def test_no_coverage_caption_for_a_focused_plan(page):
    show_plan(page, fake_plan(["css"]), focus=("css",))
    assert coverage_captions(page) == []


# --- Votes chart: compare the skills with another occupation (no LLM, no API call) ---

MATCHED = "Web and multimedia developers"
OTHER = "Software developers"
# 3 ads: python 3/3, java 2/3 -> required (share >= 0.5); sql, docker 1/3 -> nice to have
OTHER_ADS = ["Python, Java, SQL", "Python, Java", "Python, Docker"]


@pytest.fixture
def jobset(tmp_path, monkeypatch):
    """Small JobSet CSV instead of data/processed (requirements_for_occupation reads it)."""
    path = tmp_path / "jobset.csv"
    rows = [{"job_ad": "ad", "esco_id": 2512, "esco_label": OTHER, "esco_skills": s} for s in OTHER_ADS]
    rows.append({"job_ad": "ad", "esco_id": 2513, "esco_label": MATCHED, "esco_skills": "JavaScript"})
    pd.DataFrame(rows).to_csv(path, index=False)
    monkeypatch.setattr(config, "JOBSET_CSV", path)
    monkeypatch.setattr(config, "REQUIRED_SKILL_SHARE", 0.5)
    return path


@pytest.fixture
def requirement_calls(monkeypatch) -> list[str]:
    """Counts the occupation lookups of compare_occupation (to check the session cache)."""
    calls: list[str] = []

    def counted(label, query, votes):
        calls.append(label)
        return requirements_for_occupation(label, query, votes)

    monkeypatch.setattr(analysis_module, "requirements_for_occupation", counted)
    return calls


def comparable_analysis() -> AnalysisResult:
    """Analysis whose search hits voted for two occupations; the CV skill Python maps to ESCO "Python"."""
    result = make_analysis()
    return result.model_copy(update={
        "mapping": EscoMapping(matches=[SkillMatch(cv_skill="Python", esco_skill="Python", distance=0.1,
                                                   matched=True)]),
        "occupation": result.occupation.model_copy(update={"votes": {MATCHED: 12, OTHER: 4}}),
    })


def test_compare_occupation_gives_the_gap_of_that_occupation(jobset):
    original = comparable_analysis()
    compared = compare_occupation(original, OTHER)
    assert compared.occupation.occupation == OTHER
    assert compared.occupation.ad_count == 3 and compared.occupation.esco_id == 2512
    assert compared.occupation.match_score == pytest.approx(0.25)  # 4 of 16 search hits
    assert compared.occupation.votes == original.occupation.votes  # the chart stays the same
    assert compared.gap.have == ["python"]
    assert compared.gap.missing == ["java"]
    assert sorted(compared.gap.optional_missing) == ["docker", "sql"]
    assert compared.jobs.hits == []  # the analysis ads are all of the matched occupation
    assert original.gap.missing == MISSING  # the original analysis is unchanged


def test_unknown_occupation_is_an_error(jobset):
    with pytest.raises(ValueError, match="No ads found"):
        compare_occupation(comparable_analysis(), "Astronauts")


@pytest.fixture
def chart_page(page, jobset):
    page.session_state["analysis"] = comparable_analysis()
    page.run()
    assert not page.exception, page.exception
    return page


def click_bar(at: AppTest, occupation: str) -> None:
    key = f"votes_select_{at.session_state.get('votes_chart_version') or 0}"
    at.session_state[key] = {"selection": {"occupation": [{"Occupation": occupation}]}}
    at.run()
    assert not at.exception, at.exception


def subheaders(at: AppTest) -> list[str]:
    return [h.value for h in at.subheader]


def metric(at: AppTest, label: str) -> str:
    return next(m.value for m in at.metric if m.label == label)


def table(at: AppTest, key: str) -> list[str]:
    return next(df.value["Skill"].tolist() for df in at.dataframe if df.key == key)


def test_click_shows_the_gap_of_the_clicked_occupation(chart_page, requirement_calls):
    assert "Click a bar to compare your skills with another occupation" in [c.value for c in chart_page.caption]
    click_bar(chart_page, OTHER)
    assert f"Compared with: {OTHER} (selected)" in subheaders(chart_page)
    assert metric(chart_page, "Missing (required)") == "1"
    assert metric(chart_page, "Skills you have") == "1"
    assert metric(chart_page, "Occupation match") == "25%"
    match = next(m for m in chart_page.metric if m.label == "Occupation match")
    assert match.help == "4 of 16 search hits for your target role belong to this occupation"
    assert table(chart_page, f"missing_select:{OTHER}") == ["java"]
    assert requirement_calls == [OTHER]


def test_clicking_the_matched_occupation_shows_the_original_gap(chart_page, requirement_calls):
    click_bar(chart_page, MATCHED)
    assert not any(h.startswith("Compared with") for h in subheaders(chart_page))
    assert table(chart_page, "missing_select") == MISSING
    assert requirement_calls == []


def test_back_button_restores_the_matched_gap(chart_page):
    click_bar(chart_page, OTHER)
    button(chart_page, "Back to matched occupation").click().run()
    assert not chart_page.exception, chart_page.exception
    assert not any(h.startswith("Compared with") for h in subheaders(chart_page))
    assert metric(chart_page, "Missing (required)") == str(len(MISSING))
    assert table(chart_page, "missing_select") == MISSING
    assert not any(b.label == "Back to matched occupation" for b in chart_page.button)


def test_second_click_uses_the_cache(chart_page, requirement_calls):
    click_bar(chart_page, OTHER)
    chart_page.run()  # any rerun with the bar still selected
    button(chart_page, "Back to matched occupation").click().run()
    click_bar(chart_page, OTHER)
    assert f"Compared with: {OTHER} (selected)" in subheaders(chart_page)
    assert requirement_calls == [OTHER]  # computed once per occupation
    assert set(chart_page.session_state["occupation_cache"]) == {OTHER}


def test_click_does_not_change_the_plan(chart_page, llm):
    before = chart_page.session_state["learning_plan"]
    click_bar(chart_page, OTHER)
    assert chart_page.session_state["learning_plan"] == before and llm == []
    assert f"Plan for: {MATCHED} (matched occupation)" in [c.value for c in chart_page.caption]


def test_update_plan_uses_the_shown_gap(chart_page, llm):
    click_bar(chart_page, OTHER)
    chart_page.session_state[f"missing_select:{OTHER}"] = {"selection": {"rows": [0], "columns": [], "cells": []}}
    chart_page.run()
    button(chart_page, "Update plan for selected skills").click().run()
    assert not chart_page.exception, chart_page.exception

    assert [d["missing_required"] for d in llm] == [["java"]]
    assert llm[0]["occupation"] == OTHER
    assert summary(chart_page) == "Plan for java"
    assert chart_page.session_state["plan_occupation"] == OTHER
    assert f"Plan for: {OTHER} (selected in the chart)" in [c.value for c in chart_page.caption]
    key = ("Python", ROLE, chart_page.session_state["language"], ("java",), OTHER)
    assert key in chart_page.session_state["plan_cache"]  # cached per occupation

    # Back in the matched view, the plan still names the occupation it was made for
    button(chart_page, "Back to matched occupation").click().run()
    assert summary(chart_page) == "Plan for java"
    assert f"Plan for: {OTHER} (selected in the chart)" in [c.value for c in chart_page.caption]


def test_new_analysis_clears_the_selection_and_the_cache(chart_page, llm):
    # Saved analysis + plan: "Analyze my profile" runs without any LLM call
    language = chart_page.session_state["language"]
    chart_page.session_state["analysis_cache"] = {
        ("Python", ROLE): AnalysisProgress(**comparable_analysis().model_dump()),
    }
    click_bar(chart_page, OTHER)
    chart_page.session_state[f"missing_select:{OTHER}"] = {"selection": {"rows": [0], "columns": [], "cells": []}}
    chart_page.run()
    assert chart_page.session_state["occupation_cache"]

    button(chart_page, "Analyze my profile").click().run()
    assert not chart_page.exception, chart_page.exception
    assert "occupation_cache" not in chart_page.session_state
    assert not any(h.startswith("Compared with") for h in subheaders(chart_page))
    assert table(chart_page, "missing_select") == MISSING
    assert chart_page.session_state["plan_occupation"] == MATCHED
    assert chart_page.session_state["plan_cache"][("Python", ROLE, language, ())] == (
        chart_page.session_state["learning_plan"]
    )
    assert llm == []
