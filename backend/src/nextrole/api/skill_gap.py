"""Skill gap of the logged-in user: saved skills against the target role and, optionally, one job ad."""
from functools import partial

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from nextrole import config, profiles
from nextrole.analysis import (
    AnalysisProgress,
    AnalysisResult,
    compare_occupation,
    run_analysis_steps,
)
from nextrole.api.ai_choice import REFUSED
from nextrole.api.limits import CurrentUser
from nextrole.api.profile import Tracker
from nextrole.api.progress import Emit, step, stream, wants_stream
from nextrole.monitoring import log_event
from nextrole.resilience import call_tool, is_refusal, is_tool_error
from nextrole.tools.cv_skills import ExtractedSkills
from nextrole.tools.esco_mapping import skill_names
from nextrole.tools.job_ad import JobAdComparison, check_ad_text, compare_with_job_ad
from nextrole.tools.job_search import JobHit
from nextrole.tools.occupation import match_hits
from nextrole.tools.skill_coverage import CoveredSkill
from nextrole.tools.skill_evidence import (
    MentionedSkill,
    SkillEvidence,
    mentioned_skills,
)
from nextrole.tools.skill_match import MatchedSkill

router = APIRouter(tags=["skill gap"])


class SkillGapRequest(BaseModel):
    job_ad: str = ""  # optional


class OccupationGap(BaseModel):
    """The skill gap against one occupation."""

    occupation: str
    match_score: float
    match_hits: str
    ad_count: int
    have: list[str]
    missing: list[str]
    optional_missing: list[str]
    optional_mentioned: list[MentionedSkill] = []  # those in optional_missing that ads name, most ads first
    matches: list[MatchedSkill] = []  # which user skill matched which skill in have
    evidence: list[SkillEvidence] = []  # job ads per skill in missing


class SkillGapResponse(OccupationGap):
    """The gap against the matched occupation, plus everything around it."""

    target_role: str
    votes: dict[str, int]  # occupation -> search hits
    comparisons: list[OccupationGap]  # the other occupations in votes
    step_durations: dict[str, float]  # step name -> seconds
    covered: list[CoveredSkill]
    sources: list[JobHit]
    score_label: str
    job_ad: JobAdComparison | None = None
    job_ad_error: str | None = None  # the role's skill gap is shown anyway


def _occupation_gap(result: AnalysisResult) -> OccupationGap:
    occupation = result.occupation
    have = set(result.gap.have)  # lowercase names; the matches also cover the other occupations
    return OccupationGap(
        occupation=occupation.occupation,
        match_score=occupation.match_score,
        match_hits=match_hits(occupation),
        ad_count=occupation.ad_count,
        matches=[m for m in result.matches if m.required_skill.strip().lower() in have],
        evidence=result.evidence,
        # Counted here, not stored in the analysis: free, and saved learning plans get it too
        optional_mentioned=mentioned_skills(result.gap.optional_missing, occupation.occupation),
        **result.gap.model_dump(),
    )


def _comparisons(result: AnalysisResult) -> list[OccupationGap]:
    """What a click on a bar of the votes chart shows in Streamlit. No LLM call."""
    gaps = []
    for name in result.occupation.votes:
        if name == result.occupation.occupation:
            continue
        try:
            gaps.append(_occupation_gap(compare_occupation(result, name)))
        except (ValueError, OSError) as e:
            # The chart still shows the bar; it just cannot be compared
            log_event("error", step="compare_occupation", error=type(e).__name__)
    return gaps


@router.post("/skill-gap")
def skill_gap(body: SkillGapRequest, request: Request, user: CurrentUser, tracker: Tracker) -> SkillGapResponse:
    profile = profiles.get_profile(user.id, user.target_role)
    if not profile.target_role or not profile.skills:
        raise HTTPException(400, "Add a target role and skills on your profile first.")
    ad_text = body.job_ad.strip()
    if ad_text:
        # Length and input guard, before any LLM call
        try:
            check_ad_text(ad_text)
        except ValueError as e:
            raise HTTPException(400, str(e)) from None

    work = partial(_analyze, profile, ad_text, tracker)
    return stream(work) if wants_stream(request) else work(None)


def _analyze(profile: profiles.Profile, ad_text: str, tracker: Tracker, emit: Emit | None) -> SkillGapResponse:
    """The LLM part, after all checks."""
    run_config = {"callbacks": [tracker]}
    # The Streamlit pipeline; the saved (user-edited) skills replace the CV extraction step
    start = AnalysisProgress(target_role=profile.target_role, extracted=ExtractedSkills(skills=profile.skills))
    progress = run_analysis_steps(
        "", profile.target_role, start,
        on_step=lambda name: step(emit, name, "running"),
        on_step_done=lambda name, seconds: step(emit, name, "done", seconds),
        run_config=run_config,
    )
    if progress.error:
        step(emit, progress.error.step, "failed")
        # Retrying does not help if the provider refuses the model or the key
        if is_refusal(progress.error.reason):
            raise HTTPException(502, REFUSED)
        raise HTTPException(502, f"The skill gap analysis failed at step {progress.error.step}. Please try again.")

    comparison, ad_error = None, None
    if ad_text:
        step(emit, "compare_with_job_ad", "running")
        out = call_tool(
            "compare_with_job_ad", compare_with_job_ad, ad_text, skill_names(progress.mapping), run_config
        )
        step(emit, "compare_with_job_ad", "failed" if is_tool_error(out) else "done")
        if not is_tool_error(out):
            comparison = out
        elif out["retryable"]:
            ad_error = "The job ad comparison failed. Please try again."
        else:
            ad_error = "Could not compare this job ad. Check that it names skills."

    result = progress.result()
    return SkillGapResponse(
        target_role=profile.target_role,
        votes=result.occupation.votes,
        comparisons=_comparisons(result),
        step_durations=result.step_durations,
        covered=result.coverage.covered,
        sources=result.jobs.hits,
        score_label=config.SCORE_LABEL,
        job_ad=comparison,
        job_ad_error=ad_error,
        **_occupation_gap(result).model_dump(),
    )
