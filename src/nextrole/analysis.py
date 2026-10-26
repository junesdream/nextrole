"""Fixed analysis pipeline: CV + target role -> skill gap and matching job ads."""
from collections.abc import Callable, Iterator
from contextlib import contextmanager, nullcontext
from time import perf_counter

from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel

from nextrole.monitoring import log_event, logger
from nextrole.tools.cv_skills import ExtractedSkills, extract_skills
from nextrole.tools.esco_mapping import EscoMapping, map_to_esco, normalized_skills
from nextrole.tools.job_search import JobSearchResult, search_job_postings
from nextrole.tools.occupation import (
    OccupationRequirements,
    get_occupation_requirements,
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


def run_analysis(
    cv_text: str,
    target_role: str,
    on_step: Callable[[str], None] | None = None,
    on_step_done: Callable[[str, float], None] | None = None,
    run_config: RunnableConfig | None = None,
) -> AnalysisResult:
    """run_config (e.g. {"callbacks": [tracker]}) is passed to every LLM call."""
    timer = StepTimer(on_step, on_step_done)
    start = perf_counter()
    # Never log the CV itself (personal data), only its length
    logger.info("start: cv_chars=%d role=%r", len(cv_text), target_role, extra={"step": "analysis"})

    with timer.step("extract_skills"):
        extracted = extract_skills(cv_text, run_config)

    with timer.step("map_to_esco"):
        mapping = map_to_esco(extracted.skills)

    with timer.step("get_occupation_requirements"):
        occupation = get_occupation_requirements(target_role)

    coverage, gap = gap_with_coverage(
        normalized_skills(mapping), occupation.required, occupation.optional, timer, run_config
    )

    with timer.step("search_job_postings"):
        # Only ads of the matched occupation, so they fit the requirements above
        jobs = search_job_postings(target_role, esco_label=occupation.occupation)

    # The matched ESCO occupation, not the role the user typed
    log_event(
        "analysis", step="analysis", duration_s=round(perf_counter() - start, 3),
        target_occupation=occupation.occupation, match_score=occupation.match_score,
        missing=len(gap.missing), steps={name: round(s, 3) for name, s in timer.durations.items()},
    )
    return AnalysisResult(
        target_role=target_role,
        extracted=extracted,
        mapping=mapping,
        occupation=occupation,
        coverage=coverage,
        gap=gap,
        jobs=jobs,
        step_durations=timer.durations,
    )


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
