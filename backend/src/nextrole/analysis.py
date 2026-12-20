"""Fixed analysis pipeline: CV + target role -> skill gap and matching job ads."""
from collections.abc import Callable, Iterator
from contextlib import contextmanager, nullcontext
from time import perf_counter
from typing import Literal

from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel

from nextrole.monitoring import log_event, logger
from nextrole.resilience import call_tool, is_tool_error
from nextrole.tools.cv_skills import ExtractedSkills, extract_skills
from nextrole.tools.esco_mapping import EscoMapping, map_to_esco, normalized_skills
from nextrole.tools.job_search import JobSearchResult, search_job_postings
from nextrole.tools.occupation import (
    OccupationRequirements,
    get_occupation_requirements,
    requirements_for_occupation,
)
from nextrole.tools.skill_coverage import SkillCoverage, check_skill_coverage
from nextrole.tools.skill_gap import SkillGap, compute_skill_gap


class AnalysisResult(BaseModel):
    """Structured result (Pydantic)."""

    target_role: str
    extracted: ExtractedSkills
    mapping: EscoMapping
    occupation: OccupationRequirements  # incl. votes and match_score
    coverage: SkillCoverage
    gap: SkillGap
    jobs: JobSearchResult
    step_durations: dict[str, float]  # step name -> seconds


class StepTimer:
    """Measures each step and reports start/end to optional callbacks (for the UI)."""

    def __init__(
        self,
        on_step: Callable[[str], None] | None = None,
        on_step_done: Callable[[str, float], None] | None = None,
    ):
        self.on_step = on_step
        self.on_step_done = on_step_done
        self.durations: dict[str, float] = {}

    @contextmanager
    def step(self, name: str) -> Iterator[None]:
        if self.on_step:
            self.on_step(name)
        start = perf_counter()
        yield
        seconds = perf_counter() - start
        self.durations[name] = seconds
        logger.info("done in %.1fs", seconds, extra={"step": name})
        if self.on_step_done:
            self.on_step_done(name, seconds)


def gap_with_coverage(
    user_skills: list[str],
    required_skills: list[str],
    optional_skills: list[str] | None = None,
    timer: StepTimer | None = None,
    run_config: RunnableConfig | None = None,
) -> tuple[SkillCoverage, SkillGap]:
    """Skill gap where required skills covered by the user's skills (e.g. SQL -> query languages) count as present."""
    def step(name: str):
        return timer.step(name) if timer else nullcontext()

    with step("check_skill_coverage"):
        # Required skills only: the optional list can have hundreds of skills
        coverage = check_skill_coverage(user_skills, required_skills, run_config)

    with step("compute_skill_gap"):
        extended = user_skills + [c.required_skill for c in coverage.covered]
        gap = compute_skill_gap(extended, required_skills, optional_skills)
    return coverage, gap


ANALYSIS_STEPS = [
    "extract_skills",
    "map_to_esco",
    "get_occupation_requirements",
    "check_skill_coverage",
    "compute_skill_gap",
    "search_job_postings",
]
StepStatus = Literal["done", "failed", "not run"]


def compare_occupation(result: AnalysisResult, occupation: str) -> AnalysisResult:
    """The analysis as if `occupation` had matched: its requirements and the skill gap against them.

    No LLM call: the user skills are the ESCO-mapped CV skills plus the skills the coverage check counted
    for the matched occupation (coverage is not checked again for the other occupation's skills).
    Job ads: only the analysis hits of that occupation (the search was for the matched one, so usually none).
    """
    requirements = requirements_for_occupation(occupation, result.target_role, result.occupation.votes)
    user_skills = normalized_skills(result.mapping) + [c.required_skill for c in result.coverage.covered]
    gap = compute_skill_gap(user_skills, requirements.required, requirements.optional)
    jobs = result.jobs.model_copy(update={"hits": [h for h in result.jobs.hits if h.esco_label == occupation]})
    return result.model_copy(update={"occupation": requirements, "gap": gap, "jobs": jobs})


class StepError(BaseModel):
    step: str
    reason: str
    retryable: bool


class AnalysisProgress(BaseModel):
    """Results of the finished steps; a failed run keeps them, so a retry starts at the failed step."""

    target_role: str
    extracted: ExtractedSkills | None = None
    mapping: EscoMapping | None = None
    occupation: OccupationRequirements | None = None
    coverage: SkillCoverage | None = None
    gap: SkillGap | None = None
    jobs: JobSearchResult | None = None
    step_durations: dict[str, float] = {}
    error: StepError | None = None  # step that failed in the last run

    def is_done(self, step: str) -> bool:
        return getattr(self, _STEP_FIELDS[step]) is not None

    @property
    def complete(self) -> bool:
        return all(self.is_done(step) for step in ANALYSIS_STEPS)

    def statuses(self) -> list[tuple[str, StepStatus]]:
        return [
            (step, "done" if self.is_done(step) else "failed" if self.error and self.error.step == step else "not run")
            for step in ANALYSIS_STEPS
        ]

    def result(self) -> AnalysisResult:
        """The full result; only for a complete analysis (no partial result passes as complete)."""
        if not self.complete:
            raise ValueError("The analysis is not complete.")
        return AnalysisResult(**{name: getattr(self, name) for name in AnalysisResult.model_fields})


_STEP_FIELDS = {
    "extract_skills": "extracted",
    "map_to_esco": "mapping",
    "get_occupation_requirements": "occupation",
    "check_skill_coverage": "coverage",
    "compute_skill_gap": "gap",
    "search_job_postings": "jobs",
}


def _run_step(step: str, p: AnalysisProgress, cv_text: str, run_config: RunnableConfig | None):
    """One step; its inputs are the results of the earlier steps in p."""
    if step == "extract_skills":
        return extract_skills(cv_text, run_config)
    if step == "map_to_esco":
        return map_to_esco(p.extracted.skills)
    if step == "get_occupation_requirements":
        return get_occupation_requirements(p.target_role)
    if step == "check_skill_coverage":
        # Required skills only: the optional list can have hundreds of skills
        return check_skill_coverage(normalized_skills(p.mapping), p.occupation.required, run_config)
    if step == "compute_skill_gap":
        extended = normalized_skills(p.mapping) + [c.required_skill for c in p.coverage.covered]
        return compute_skill_gap(extended, p.occupation.required, p.occupation.optional)
    if step == "search_job_postings":
        # Only ads of the matched occupation, so they fit the requirements above
        return search_job_postings(p.target_role, esco_label=p.occupation.occupation)
    raise ValueError(f"Unknown step {step!r}")


def run_analysis_steps(
    cv_text: str,
    target_role: str,
    progress: AnalysisProgress | None = None,
    on_step: Callable[[str], None] | None = None,
    on_step_done: Callable[[str, float], None] | None = None,
    run_config: RunnableConfig | None = None,
) -> AnalysisProgress:
    """Run the steps that are not done yet, in order; stop at the first failed step. Never raises.

    Each step runs via resilience.call_tool (timeout, failure simulator). Pass the progress of a failed
    run to retry: finished steps are kept, the run starts at the failed step.
    """
    progress = progress.model_copy(deep=True) if progress else AnalysisProgress(target_role=target_role)
    progress.error = None
    # Never log the CV itself (personal data), only its length
    logger.info("start: cv_chars=%d role=%r", len(cv_text), target_role, extra={"step": "analysis"})

    for step in ANALYSIS_STEPS:
        if progress.is_done(step):
            continue
        if on_step:
            on_step(step)
        start = perf_counter()
        out = call_tool(step, _run_step, step, progress, cv_text, run_config)
        if is_tool_error(out):
            progress.error = StepError(step=step, reason=out["reason"], retryable=out["retryable"])
            return progress
        seconds = perf_counter() - start
        setattr(progress, _STEP_FIELDS[step], out)
        progress.step_durations[step] = seconds
        logger.info("done in %.1fs", seconds, extra={"step": step})
        if on_step_done:
            on_step_done(step, seconds)

    # The matched ESCO occupation, not the role the user typed
    log_event(
        "analysis", step="analysis", duration_s=round(sum(progress.step_durations.values()), 3),
        target_occupation=progress.occupation.occupation, match_score=progress.occupation.match_score,
        missing=len(progress.gap.missing), steps={name: round(s, 3) for name, s in progress.step_durations.items()},
    )
    return progress


def run_analysis(
    cv_text: str,
    target_role: str,
    on_step: Callable[[str], None] | None = None,
    on_step_done: Callable[[str, float], None] | None = None,
    run_config: RunnableConfig | None = None,
) -> AnalysisResult:
    """All steps at once; raises RuntimeError if a step fails.

    run_config (e.g. {"callbacks": [tracker]}) is passed to every LLM call.
    """
    progress = run_analysis_steps(cv_text, target_role, None, on_step, on_step_done, run_config)
    if progress.error:
        raise RuntimeError(f"Analysis step {progress.error.step} failed: {progress.error.reason}")
    return progress.result()


if __name__ == "__main__":
    sample_cv = """Data analysis with Python and SQL. Small website with React. Git."""
    result = run_analysis(
        sample_cv,
        "Web developer",
        on_step_done=lambda name, seconds: print(f"{name} – {seconds:.1f} s"),
    )
    print(f"\n{result.occupation.occupation} (match {result.occupation.match_score:.2f})")
    print(f"have: {result.gap.have}")
    print(f"missing: {result.gap.missing}")
