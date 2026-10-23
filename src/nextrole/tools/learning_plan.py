"""Tool: create a prioritized learning plan from an analysis (LLM, structured output)."""
import json

import openai
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel, Field
from pydantic.json_schema import SkipJsonSchema

from nextrole.analysis import AnalysisResult
from nextrole.monitoring import with_step
from nextrole.prompts import LEARNING_PLAN_SYSTEM
from nextrole.tools.cv_skills import get_llm

MAX_OPTIONAL = 10  # only the most common nice-to-have skills go to the LLM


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


def create_learning_plan(
    analysis: AnalysisResult,
    language: str,
    run_config: RunnableConfig | None = None,
) -> LearningPlan:
    # Compact input: the full optional list can have hundreds of skills
    data = {
        "target_role": analysis.target_role,
        "occupation": analysis.occupation.occupation,
        "match_score": analysis.occupation.match_score,
        "have": analysis.gap.have,
        "missing_required": analysis.gap.missing,
        "missing_nice_to_have": analysis.gap.optional_missing[:MAX_OPTIONAL],
        "job_ads": [
            {"ad_id": h.ad_id, "snippet": h.snippet} for h in analysis.jobs.hits
        ],
    }

    llm = get_llm().with_structured_output(LearningPlan)
    messages = [
        SystemMessage(LEARNING_PLAN_SYSTEM.format(language=language)),
        HumanMessage(json.dumps(data, ensure_ascii=False)),
    ]
    try:
        plan = llm.invoke(messages, config=with_step(run_config, "create_learning_plan"))
    except openai.APIError as e:
        raise RuntimeError(
            f"LLM call for the learning plan failed ({type(e).__name__}): {e}"
        ) from e

    # Drop ad_ids the LLM made up (not in the job hits)
    known = {h.ad_id for h in analysis.jobs.hits}
    for step in plan.steps:
        step.evidence_ad_ids = [i for i in step.evidence_ad_ids if i in known]
    return plan
