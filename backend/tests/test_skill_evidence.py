"""Job ad evidence per missing skill (fake ads, search and LLM; no API calls)."""
import json

import httpx
import openai
import pandas as pd
import pytest
from langchain_core.documents import Document

from nextrole import analysis, config
from nextrole.rag import embedding_cache
from nextrole.tools import learning_plan, skill_evidence
from nextrole.tools.learning_plan import LearningPlan, PlanStep, create_learning_plan
from nextrole.tools.occupation import OccupationRequirements
from nextrole.tools.skill_coverage import SkillCoverage
from nextrole.tools.skill_evidence import (
    Ad,
    Mention,
    Mentions,
    find_evidence,
    keyword_evidence,
    mentioned_skills,
    search_evidence,
)
from nextrole.tools.skill_gap import SkillGap

# Before conftest replaces them
REAL_ROLE_ADS = skill_evidence.role_ads
REAL_CANDIDATES = skill_evidence.semantic_candidates

ADS = {
    1: Ad("We build web apps. You write JavaScript and HTML every day.", set()),
    2: Ad("You know Python. Docker is a plus.", {"docker"}),
    3: Ad("You keep our releases automatic: every commit is built, tested and shipped.", {"ci/cd"}),
}


@pytest.fixture(autouse=True)
def ads(monkeypatch):
    monkeypatch.setattr(skill_evidence, "role_ads", lambda occupation: ADS)


@pytest.fixture
def search(monkeypatch):
    """Semantic candidates per skill; records which skills were searched."""
    result: dict = {"candidates": {}, "searched": []}

    def candidates(skills, occupation, ads):
        result["searched"].append(list(skills))
        return {s: result["candidates"].get(s, []) for s in skills}

    monkeypatch.setattr(skill_evidence, "semantic_candidates", candidates)
    return result


@pytest.fixture
def llm(monkeypatch):
    """The evidence check answers with result["mentions"]; records the input of every call."""
    result: dict = {"mentions": [], "inputs": [], "run_configs": []}

    def invoke(schema, messages, run_config, step):
        result["inputs"].append(json.loads(messages[-1].content))
        result["run_configs"].append(run_config)
        return Mentions(mentions=result["mentions"])

    monkeypatch.setattr(skill_evidence, "invoke_structured", invoke)
    return result


def cited(entry):
    return [(a.ad_id, a.method) for a in entry.ads]


def test_skill_named_in_an_ad_needs_no_api_call(search, llm):
    [docker, html] = find_evidence(["docker", "html"], "Web")
    assert (docker.status, cited(docker)) == ("found", [(2, "keyword")])
    assert docker.ads[0].quote == "Docker is a plus."
    assert cited(html) == [(1, "keyword")]
    assert search["searched"] == [] and llm["inputs"] == []


@pytest.mark.parametrize("skill, text, found", [
    ("java", "We use JavaScript.", False),
    ("c", "We use C++ and C#.", False),
    ("r", "You join our R&D team.", False),
    ("python (computer programming)", "You write Python.", True),
    ("swift (computer programming)", "We value swift answers.", False),
    ("query  languages", "Good with query\nlanguages.", True),
    ("c#", "C#, .NET and SQL.", True),
])
def test_keyword_match_is_on_whole_words(search, monkeypatch, skill, text, found):
    monkeypatch.setattr(skill_evidence, "role_ads", lambda occupation: {5: Ad(text, set())})
    [entry] = find_evidence([skill], "Web")
    assert entry.status == ("found" if found else "none")


def test_every_ad_is_searched_and_annotated_ads_come_first(search, monkeypatch):
    many = {i: Ad("no match here", set()) for i in range(50)}
    many |= {i: Ad("We use Git.", set()) for i in (40, 41, 42, 43)}
    many[49] = Ad("We use Git.", {"git"})
    monkeypatch.setattr(skill_evidence, "role_ads", lambda occupation: many)
    [git] = find_evidence(["git"], "Web")
    assert [a.ad_id for a in git.ads] == [49, 40, 41]  # config.EVIDENCE_ADS_PER_SKILL


def test_other_words_are_checked_by_the_llm_in_one_call(search, llm):
    search["candidates"] = {"ci/cd": [3, 2], "continuous delivery": [3]}
    llm["mentions"] = [
        Mention(skill="CI/CD", ad_id=3, quote="every commit is built,  tested and shipped"),
        Mention(skill="continuous delivery", ad_id=3, quote="we do continuous delivery"),  # not in the ad
        Mention(skill="ci/cd", ad_id=1, quote="You write JavaScript"),  # not a candidate
    ]
    run_config = {"callbacks": []}

    ci, delivery, rust = find_evidence(["ci/cd", "continuous delivery", "rust"], "Web", run_config)

    assert (ci.status, cited(ci)) == ("found", [(3, "verified")])
    assert ci.ads[0].quote == "every commit is built, tested and shipped"
    assert delivery.status == "none" and rust.status == "none"
    assert len(llm["inputs"]) == 1 and llm["run_configs"] == [run_config]  # tracked for the budget
    data = llm["inputs"][0]
    assert [s["skill"] for s in data["skills"]] == ["ci/cd", "continuous delivery"]
    assert sorted(data["ads"]) == ["2", "3"]  # every ad text once


def test_no_candidates_no_llm_call(search, llm):
    [rust] = find_evidence(["rust"], "Web")
    assert rust.status == "none" and llm["inputs"] == []


def test_free_search_does_not_claim_that_there_is_no_ad(search, llm):
    docker, rust = keyword_evidence(["docker", "rust"], "Web")
    assert docker.status == "found" and (rust.status, rust.ads) == ("unchecked", [])
    assert search["searched"] == [] and llm["inputs"] == []


def test_mentioned_skills_are_sorted_by_ads_without_api_calls(search, llm, monkeypatch):
    many = {i: Ad("We use Git. Git daily.", set()) for i in range(5)}
    many[5] = Ad("Docker and Python (both).", set())
    many[6] = Ad("You write python.", {"abap"})  # listed by the dataset, but not named in the text
    monkeypatch.setattr(skill_evidence, "role_ads", lambda occupation: many)

    found = mentioned_skills(["abap", "docker", "python (computer programming)", "git"], "Web")

    # Every ad counts once; "python" in lowercase does not count for the name with a qualifier
    assert [(m.skill, m.ad_count) for m in found] == [("git", 5), ("docker", 1), ("python (computer programming)", 1)]
    assert search["searched"] == [] and llm["inputs"] == []


@pytest.mark.parametrize("skill, text, count", [
    ("java", "We use JavaScript.", 0),
    ("technical drawings", "You read Technical\ndrawings.", 1),
    ("c++", "C++ and C#.", 1),
])
def test_mentioned_skills_match_whole_words(monkeypatch, skill, text, count):
    monkeypatch.setattr(skill_evidence, "role_ads", lambda occupation: {5: Ad(text, set())})
    assert sum(m.ad_count for m in mentioned_skills([skill], "Web")) == count


def test_failed_check_is_an_error_not_no_ad(search, monkeypatch):
    def broken(*args):
        raise openai.APIConnectionError(request=httpx.Request("POST", config.OPENROUTER_BASE_URL))

    search["candidates"] = {"ci/cd": [3]}
    monkeypatch.setattr(skill_evidence, "invoke_structured", broken)
    with pytest.raises(RuntimeError, match="job ad evidence failed .APIConnectionError"):
        find_evidence(["ci/cd"], "Web")


def test_sources_are_the_cited_ads(search):
    evidence, jobs = search_evidence(["docker", "python"], "Web", "Web developer")
    assert [e.status for e in evidence] == ["found", "found"]
    assert [(h.ad_id, h.score, h.esco_label) for h in jobs.hits] == [(2, None, "Web")]


def test_nothing_missing_reads_nothing(monkeypatch):
    monkeypatch.setattr(skill_evidence, "role_ads", lambda occupation: pytest.fail("read"))
    evidence, jobs = search_evidence([], "Web", "Web developer")
    assert evidence == [] and jobs.hits == [] and keyword_evidence([], "Web") == []
    assert mentioned_skills([], "Web") == []


def test_candidates_use_one_embedding_call_and_both_searches(monkeypatch):
    calls, filters = [], []

    def hits(*ids):
        return [(Document(page_content="", metadata={"ad_id": i}), 0.5) for i in ids]

    class Store:
        def similarity_search_by_vector_with_relevance_scores(self, vector, k, filter):
            filters.append(filter)
            return hits(1, 2, 99)  # 99: not in the CSV

    def request(texts):
        calls.append(list(texts))
        return [[1.0, 0.0] for _ in texts]

    monkeypatch.setattr(embedding_cache, "_request_embeddings", request)
    monkeypatch.setattr(skill_evidence.retriever, "get_store", lambda name: Store())
    monkeypatch.setattr(skill_evidence, "bm25_search", lambda name, query, k, where: hits(3))
    monkeypatch.setattr(config, "EVIDENCE_CANDIDATES", 2)

    found = REAL_CANDIDATES(["ci/cd", "rust"], "Web", ADS)

    assert found == {"ci/cd": [3, 1], "rust": [1, 3]}  # ad 3 is listed for ci/cd, so it comes first
    assert calls == [["ci/cd", "rust"]] and filters == [{"esco_label": "Web"}] * 2


def test_role_ads_reads_only_the_occupation(tmp_path, monkeypatch):
    path = tmp_path / "jobset.csv"
    pd.DataFrame([
        {"job_ad": "a", "esco_label": "Other", "esco_skills": "x"},
        {"job_ad": "b", "esco_label": "Web", "esco_skills": "Git, HTML"},
    ]).to_csv(path, index=False)
    monkeypatch.setattr(config, "JOBSET_CSV", path)
    assert REAL_ROLE_ADS("Web") == {1: Ad("b", {"git", "html"})}


# --- Analysis and learning plan ---

def done_analysis(missing) -> analysis.AnalysisResult:
    evidence, jobs = search_evidence(missing[:1], "Web", "Web developer")
    return analysis.AnalysisResult(
        target_role="Web developer", extracted={"skills": ["x"]}, mapping={"matches": []},
        occupation=OccupationRequirements(
            query="Web developer", occupation="Web", esco_id=1, match_score=1.0, ad_count=3,
            required=missing, optional=[], votes={"Web": 1},
        ),
        coverage=SkillCoverage(covered=[]), gap=SkillGap(have=[], missing=missing, optional_missing=[]),
        evidence=evidence, jobs=jobs, step_durations={},
    )


def test_analysis_step_stores_evidence_per_missing_skill(search, monkeypatch):
    occupation = done_analysis(["docker"]).occupation.model_copy(update={"required": ["docker", "rust"]})
    start = analysis.AnalysisProgress(
        target_role="Web developer", extracted={"skills": ["x"]}, mapping={"matches": []},
        occupation=occupation, coverage=SkillCoverage(covered=[]),
    )

    progress = analysis.run_analysis_steps("", "Web developer", start)

    assert progress.error is None
    assert [(e.skill, e.status) for e in progress.evidence] == [("docker", "found"), ("rust", "none")]
    assert [h.ad_id for h in progress.jobs.hits] == [2]
    saved = analysis.AnalysisProgress.model_validate_json(progress.model_dump_json())
    assert saved.evidence == progress.evidence


def test_plan_evidence_comes_from_the_search_not_the_llm(search, monkeypatch):
    inputs = []

    def plan(schema, messages, run_config, step):
        inputs.append(json.loads(messages[-1].content))
        return LearningPlan(summary="s", steps=[
            PlanStep(skill=s, why="w", action="a", duration_weeks=1, evidence_ad_ids=[999])
            for s in inputs[-1]["missing_required"]
        ])

    monkeypatch.setattr(learning_plan, "invoke_structured", plan)
    result = done_analysis(["docker", "html", "rust"])  # only docker was searched by the analysis

    steps = create_learning_plan(result, "English").steps

    assert [(s.evidence_ad_ids, s.evidence_status) for s in steps] == [([2], "found"), ([1], "found"), ([], "none")]
    assert search["searched"] == [["rust"]]  # html is named in an ad, docker is known
    assert inputs[0]["evidence"] == [
        {"skill": "docker", "ads": [{"ad_id": 2, "quote": "Docker is a plus."}]},
        {"skill": "html", "ads": [{"ad_id": 1, "quote": "You write JavaScript and HTML every day."}]},
    ]
    assert "evidence_ad_ids" not in PlanStep.model_json_schema()["properties"]
