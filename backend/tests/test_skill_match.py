"""Semantic skill matching and the embedding cache (fake vectors, no API calls)."""
import contextvars

import httpx
import openai
import pytest
from langchain_openai import OpenAIEmbeddings

from nextrole import analysis, config
from nextrole.evaluation import skill_match_eval
from nextrole.monitoring import UsageTracker
from nextrole.rag import embedding_cache
from nextrole.runtime import set_usage_tracker, use_session
from nextrole.tools import job_ad
from nextrole.tools.esco_mapping import EscoMapping, SkillMatch, skill_names
from nextrole.tools.job_search import JobSearchResult
from nextrole.tools.occupation import OccupationRequirements
from nextrole.tools.skill_coverage import SkillCoverage
from nextrole.tools.skill_match import match_skills, unmatched

REAL_REQUEST = embedding_cache._request_embeddings  # before conftest replaces it

# Cosine to "CI/CD": CI 0.8, continuous delivery 0.9, Excel 0. "test automation" is its own direction
VECTORS = {
    "CI/CD": [1.0, 0.0, 0.0],
    "CI": [0.8, 0.6, 0.0],
    "continuous delivery": [0.9, 0.0, 0.436],
    "test automation": [0.0, 0.0, 1.0],
    "Jest": [0.0, 0.6, 0.8],
    "Excel": [0.0, 1.0, 0.0],
}


@pytest.fixture(autouse=True)
def calls(monkeypatch):
    """The texts of every embedding call."""
    made: list[list[str]] = []

    def request(texts):
        made.append(list(texts))
        return [VECTORS.get(text, [0.0, 0.0, 0.0]) for text in texts]

    monkeypatch.setattr(embedding_cache, "_request_embeddings", request)
    monkeypatch.setattr(config, "SKILL_MATCH_MIN_SIMILARITY", 0.75)
    return made


def pairs(matches):
    return [(m.required_skill, m.user_skill, m.method) for m in matches]


def test_equal_names_match_without_an_embedding_call(calls):
    matches = match_skills([" python ", "SQL"], ["Python", "sql"])
    assert pairs(matches) == [("Python", "python", "exact"), ("sql", "SQL", "exact")]
    assert calls == []


def test_similar_names_match_with_the_best_user_skill():
    matches = match_skills(["Excel", "CI", "continuous delivery", "Jest"], ["CI/CD", "test automation"])
    assert pairs(matches) == [("CI/CD", "continuous delivery", "similar"), ("test automation", "Jest", "similar")]
    assert [m.similarity for m in matches] == [0.9, 0.8]


def test_exact_name_wins_over_a_similar_one():
    matches = match_skills(["continuous delivery", "ci/cd"], ["CI/CD"])
    assert pairs(matches) == [("CI/CD", "ci/cd", "exact")]


def test_threshold_comes_from_config(monkeypatch):
    assert pairs(match_skills(["CI"], ["CI/CD"])) == [("CI/CD", "CI", "similar")]
    monkeypatch.setattr(config, "SKILL_MATCH_MIN_SIMILARITY", 0.85)
    assert match_skills(["CI"], ["CI/CD"]) == []
    assert unmatched(["CI/CD"], []) == ["CI/CD"]


def test_one_batched_call_then_the_cache(calls):
    match_skills(["CI", "Jest"], ["CI/CD", "test automation"])
    assert calls == [["CI/CD", "test automation", "CI", "Jest"]]
    match_skills(["CI", "Excel"], ["CI/CD"])
    assert calls[1:] == [["Excel"]]  # only the new name
    assert b"test automation" not in config.EMBEDDING_CACHE_DB.read_bytes()  # hashes only


def test_unusable_cache_still_matches(calls, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "EMBEDDING_CACHE_DB", tmp_path)  # a folder, not a database
    assert match_skills(["CI"], ["CI/CD"]) and match_skills(["CI"], ["CI/CD"])
    assert len(calls) == 2


def test_nothing_to_compare(calls):
    assert match_skills([], ["CI/CD"]) == []
    assert match_skills(["CI"], []) == []
    assert calls == []


def test_the_users_own_wording_is_reported():
    mapping = EscoMapping(matches=[
        SkillMatch(cv_skill="HTML", esco_skill="use markup languages", distance=0.3, matched=True),
    ])
    matches = match_skills(skill_names(mapping), ["use markup languages"])
    assert pairs(matches) == [("use markup languages", "HTML", "exact")]


def test_failed_embedding_call_is_a_runtime_error(monkeypatch):
    def broken(texts):
        raise openai.APIConnectionError(request=httpx.Request("POST", config.OPENROUTER_BASE_URL))

    monkeypatch.setattr(embedding_cache, "_request_embeddings", broken)
    with pytest.raises(RuntimeError, match="skill matching failed .APIConnectionError"):
        match_skills(["CI"], ["CI/CD"])


def test_call_uses_the_request_key_and_counts_the_cost(monkeypatch):
    keys = []

    def embed_documents(self, texts, *args, **kwargs):
        keys.append(self.openai_api_key.get_secret_value())
        return [[1.0, 0.0] for _ in texts]

    monkeypatch.setattr(OpenAIEmbeddings, "embed_documents", embed_documents)
    monkeypatch.setattr(embedding_cache, "_request_embeddings", REAL_REQUEST)
    tracker = UsageTracker()

    def request():
        use_session(None, "my-own-key-1234567890")
        set_usage_tracker(tracker)
        match_skills(["CI"], ["CI/CD"])
        match_skills(["CI"], ["CI/CD"])  # cached: no second call, no second charge

    contextvars.copy_context().run(request)
    assert keys == ["my-own-key-1234567890"]
    price = config.PRICES_PER_1M[config.EMBEDDING_MODEL]["input"]
    totals = tracker.totals()
    assert totals["calls"] == 1 and totals["input_tokens"] > 0
    assert totals["cost"] == pytest.approx(totals["input_tokens"] * price / 1_000_000)


# --- Both comparisons ---

def mapping(skills):
    return EscoMapping(matches=[SkillMatch(cv_skill=s, esco_skill=s, distance=0.1, matched=True) for s in skills])


def test_analysis_counts_similar_skills_also_for_other_occupations(calls, monkeypatch):
    def requirements(label, required):
        return OccupationRequirements(
            query="Developer", occupation=label, esco_id=1, match_score=0.5, ad_count=10,
            required=required, optional=[], votes={"Web": 3, "Test": 1},
        )

    checked = []
    monkeypatch.setattr(analysis, "map_to_esco", mapping)
    monkeypatch.setattr(analysis, "get_occupation_requirements", lambda role: requirements("Web", ["CI/CD"]))
    monkeypatch.setattr(analysis, "requirements_for_occupation",
                        lambda label, query, votes: requirements(label, ["test automation"]))
    monkeypatch.setattr(analysis, "check_skill_coverage",
                        lambda user, required, run_config=None: checked.append(required) or SkillCoverage(covered=[]))
    monkeypatch.setattr(analysis, "search_job_postings", lambda role, esco_label=None: JobSearchResult(query=role, hits=[]))
    start = analysis.AnalysisProgress(target_role="Developer", extracted={"skills": ["CI", "Jest"]})

    progress = analysis.run_analysis_steps("", "Developer", start)

    assert progress.error is None and progress.gap.have == ["ci/cd"] and progress.gap.missing == []
    assert checked == [[]]  # nothing left for the LLM
    assert len(calls) == 1
    # The other occupation uses the stored matches, without a new call
    other = analysis.compare_occupation(progress.result(), "Test")
    assert other.gap.have == ["test automation"] and len(calls) == 1
    # A saved record keeps them
    saved = analysis.AnalysisProgress.model_validate_json(progress.model_dump_json())
    assert saved.matches == progress.matches


def test_failed_embedding_call_fails_the_coverage_step(monkeypatch):
    def broken(*args):
        raise RuntimeError("Embedding API call for skill matching failed (PermissionDeniedError)")

    monkeypatch.setattr(analysis, "match_skills", broken)
    start = analysis.AnalysisProgress(
        target_role="Developer", extracted={"skills": ["CI"]}, mapping=mapping(["CI"]),
        occupation=OccupationRequirements(
            query="Developer", occupation="Web", esco_id=1, match_score=1.0, ad_count=10,
            required=["CI/CD"], optional=[], votes={"Web": 1},
        ),
    )
    progress = analysis.run_analysis_steps("", "Developer", start)
    assert progress.error.step == "check_skill_coverage" and progress.coverage is None and progress.matches == []


def test_job_ad_shows_which_skill_matched(monkeypatch):
    checked = []
    monkeypatch.setattr(job_ad, "extract_job_ad_skills", lambda text, run_config=None: job_ad.JobAdSkills(
        title=None, must_have=["CI/CD", "Kotlin"], nice_to_have=["test automation"]))
    monkeypatch.setattr(job_ad, "map_to_esco", mapping)
    monkeypatch.setattr(job_ad, "check_skill_coverage",
                        lambda user, required, run_config=None, strict=False:
                        checked.append(required) or SkillCoverage(covered=[]))

    result = job_ad.compare_with_job_ad("an ad", ["CI", "Jest"])

    assert result.have == ["CI/CD", "test automation"]
    assert result.missing_required == ["Kotlin"] and result.missing_nice_to_have == []
    assert pairs(result.matches) == [("CI/CD", "CI", "similar"), ("test automation", "Jest", "similar")]
    assert checked == [["Kotlin"]]


def test_gap_with_coverage_returns_the_matches(monkeypatch):
    monkeypatch.setattr(analysis, "check_skill_coverage", lambda *args: SkillCoverage(covered=[]))
    _, gap, matches = analysis.gap_with_coverage(["CI"], ["CI/CD"], ["Excel"])
    assert gap.have == ["ci/cd"] and gap.optional_missing == ["excel"]
    assert pairs(matches) == [("CI/CD", "CI", "similar")]


# --- Evaluation script ---

def test_evaluation_scores_and_report():
    labelled = [
        skill_match_eval.Pair(user="CI", required="CI/CD", match=True),
        skill_match_eval.Pair(user="Jest", required="test automation", match=True),
        skill_match_eval.Pair(user="Excel", required="CI/CD", match=False),
    ]
    values = skill_match_eval.pair_similarities(labelled)
    assert values == pytest.approx([0.8, 0.8, 0.0], abs=1e-3)
    score = skill_match_eval.evaluate(labelled, values, 0.85)
    assert (score.true_positive, score.false_positive, score.false_negative) == (0, 0, 2)
    assert (score.precision, score.recall, score.f1) == (1.0, 0.0, 0.0)
    assert "| 0.75 (config) | 1.00 | 1.00 |" in skill_match_eval.report(labelled, values)


def test_labelled_pairs_are_valid():
    labelled = skill_match_eval.load_pairs()
    assert {p.match for p in labelled} == {True, False}
    assert all(p.user.lower() != p.required.lower() for p in labelled)  # equal names need no embedding
    assert len({(p.user, p.required) for p in labelled}) == len(labelled)
