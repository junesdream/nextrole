"""Tool: create a prioritized learning plan from an analysis (LLM, structured output)."""
import json

import openai
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel, Field
from pydantic.json_schema import SkipJsonSchema

from nextrole.analysis import AnalysisResult
from nextrole.monitoring import logger
from nextrole.prompts import LEARNING_PLAN_FOCUS_SYSTEM, LEARNING_PLAN_SYSTEM
from nextrole.tools.cv_skills import invoke_structured

MAX_OPTIONAL = 10  # only the most common nice-to-have skills go to the LLM
MAX_FOCUS_SKILLS = 6  # a plan has at most 6 steps (see the prompts)
STEP = "create_learning_plan"


class PlanStep(BaseModel):
    skill: str
    why: str                    # link to the job ads
    action: str                 # concrete task
    duration_weeks: int
    evidence_ad_ids: list[int]  # ad_ids from the analysis job hits
    # Learning resources the user accepted (Context7); not in the LLM schema
    resources: SkipJsonSchema[list[dict]] = Field(default_factory=list)


def add_resource(step: PlanStep, resource: dict) -> bool:
    """Add a resource to a step; the same URL twice is ignored. True if it was added."""
    if any(r.get("url") == resource.get("url") for r in step.resources):
        return False
    step.resources.append(resource)
    return True


class LearningPlan(BaseModel):
    """Structured result (Pydantic)."""

    summary: str
    steps: list[PlanStep]


def selected_skills(skills: list[str], rows: list[int]) -> list[str]:
    """Skills of the selected table rows, in table order (rows from a dataframe selection)."""
    chosen = set(rows)
    return [skill for i, skill in enumerate(skills) if i in chosen]


def focus_key(skills: list[str]) -> tuple[str, ...]:
    """Sorted, unique skills: the same selection in any order gives the same plan_cache key. () = full plan."""
    return tuple(sorted(set(skills)))


def focus_plan_skills(analysis: AnalysisResult, focus_skills: list[str] | tuple[str, ...]) -> list[str]:
    """The selected skills that are planned: missing skills only, in gap priority order, at most MAX_FOCUS_SKILLS."""
    chosen = set(focus_skills)
    return [s for s in analysis.gap.missing if s in chosen][:MAX_FOCUS_SKILLS]


def _norm(skill: str) -> str:
    return skill.strip().casefold()


def keep_focus_steps(plan: LearningPlan, skills: list[str]) -> LearningPlan:
    """Only one step per planned skill (case-insensitive, trimmed); extra, translated or repeated steps are dropped."""
    by_name = {_norm(s): s for s in skills}
    kept, seen = [], set()
    for i, step in enumerate(plan.steps, 1):
        name = _norm(step.skill)
        if name not in by_name or name in seen:
            # Position only: the step text is LLM output
            reason = "repeats a selected skill" if name in seen else "skill is not one of the selected skills"
            logger.warning("dropped plan step %d of %d: %s", i, len(plan.steps), reason, extra={"step": STEP})
            continue
        seen.add(name)
        kept.append(step.model_copy(update={"skill": by_name[name]}))  # the name exactly as selected
    return plan.model_copy(update={"steps": kept})


def unplanned_skills(plan: LearningPlan, skills: list[str]) -> list[str]:
    """Planned skills without a step in the plan (in the given order)."""
    have = {_norm(step.skill) for step in plan.steps}
    return [s for s in skills if _norm(s) not in have]


def plan_input(analysis: AnalysisResult, focus_skills: list[str] | tuple[str, ...] = ()) -> dict:
    """The data the LLM gets. With focus_skills: only these missing skills (see focus_plan_skills), no nice-to-have."""
    missing = analysis.gap.missing
    optional = analysis.gap.optional_missing[:MAX_OPTIONAL]
    if focus_skills:
        missing = focus_plan_skills(analysis, focus_skills)
        if not missing:
            raise ValueError("None of the selected skills is a missing skill.")
        optional = []
    # Compact input: the full optional list can have hundreds of skills
    return {
        "target_role": analysis.target_role,
        "occupation": analysis.occupation.occupation,
        "match_score": analysis.occupation.match_score,
        "have": analysis.gap.have,
        "missing_required": missing,
        "missing_nice_to_have": optional,
        "job_ads": [
            {"ad_id": h.ad_id, "snippet": h.snippet} for h in analysis.jobs.hits
        ],
    }


def create_learning_plan(
    analysis: AnalysisResult,
    language: str,
    run_config: RunnableConfig | None = None,
    focus_skills: list[str] | tuple[str, ...] = (),
) -> LearningPlan:
    """Plan for all missing skills, or only for focus_skills (a selection of analysis.gap.missing).

    A focused plan keeps only one step per planned skill; see unplanned_skills for skills the LLM left out.
    """
    data = plan_input(analysis, focus_skills)
    system = LEARNING_PLAN_FOCUS_SYSTEM if focus_skills else LEARNING_PLAN_SYSTEM

    messages = [
        SystemMessage(system.format(language=language)),
        HumanMessage(json.dumps(data, ensure_ascii=False)),
    ]
    try:
        plan = invoke_structured(LearningPlan, messages, run_config, STEP)
    except openai.APIError as e:
        raise RuntimeError(
            f"LLM call for the learning plan failed ({type(e).__name__}): {e}"
        ) from e

    # Drop ad_ids the LLM made up (not in the job hits)
    known = {h.ad_id for h in analysis.jobs.hits}
    for step in plan.steps:
        step.evidence_ad_ids = [i for i in step.evidence_ad_ids if i in known]
    if focus_skills:
        plan = keep_focus_steps(plan, data["missing_required"])
    return plan
