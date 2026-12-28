"""Tool: create a prioritized learning plan from an analysis (LLM, structured output)."""
import json
import re

import openai
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel, ConfigDict, Field
from pydantic.json_schema import SkipJsonSchema

from nextrole.analysis import AnalysisResult
from nextrole.llm import invoke_structured
from nextrole.monitoring import logger
from nextrole.prompts import LEARNING_PLAN_FOCUS_SYSTEM, LEARNING_PLAN_SYSTEM
from nextrole.tools.skill_evidence import (
    AdEvidence,
    EvidenceStatus,
    SkillEvidence,
    find_evidence,
)

MAX_OPTIONAL = 10  # only the most common nice-to-have skills go to the LLM
MAX_FOCUS_SKILLS = 6  # a plan has at most 6 steps (see the prompts)
STEP = "create_learning_plan"
MAX_DELIVERABLES = 5  # the prompts ask for 2-5
NO_EVIDENCE = "no supporting ad"  # only if the ads were searched and none mentions the skill
NOT_CHECKED = "not checked"  # e.g. plans saved before evidence was searched per skill
# Full plan in another language: "Translated name (ESCO name)"; also a duplicate like "Java (java)"
_ESCO_IN_BRACKETS = re.compile(r"\(([^()]+)\)\s*$")


def _require_deliverables(schema: dict) -> None:
    # The LLM must fill deliverables; the default below is only for plans created before the field existed
    schema.setdefault("required", []).append("deliverables")


class PlanStep(BaseModel):
    model_config = ConfigDict(json_schema_extra=_require_deliverables)

    skill: str
    why: str                    # link to the job ads
    action: str                 # one short sentence: the concrete task
    deliverables: list[str] = Field(default_factory=list)  # 2-5 short items to show when done
    duration_weeks: int
    # Evidence is set from the search per skill, never by the LLM
    evidence_ad_ids: SkipJsonSchema[list[int]] = Field(default_factory=list)
    evidence_ads: SkipJsonSchema[list[AdEvidence]] = Field(default_factory=list)
    evidence_status: SkipJsonSchema[EvidenceStatus] = "unchecked"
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


def step_deliverables(step: PlanStep) -> list[str]:
    """Deliverables of a step; [] for steps cached before the field existed (old class, no attribute)."""
    return getattr(step, "deliverables", None) or []


def evidence_text(step: PlanStep) -> str:
    """Evidence of a step for the UI: "ad 918, ad 1020", "no supporting ad" or "not checked"."""
    if step.evidence_ad_ids:
        return ", ".join(f"ad {a}" for a in step.evidence_ad_ids)
    return NO_EVIDENCE if getattr(step, "evidence_status", None) == "none" else NOT_CHECKED


def overview_rows(plan: LearningPlan) -> list[dict]:
    """One row per step for the overview table: Skill | Weeks | Evidence."""
    return [{"Skill": s.skill, "Weeks": s.duration_weeks, "Evidence": evidence_text(s)} for s in plan.steps]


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


def _step_label(skill: str, by_name: dict[str, str]) -> str | None:
    """Exact label for a step's skill: the whole name, or the ESCO name in trailing brackets
    ("Web-Programmierung (web programming)", "Java (java)"). None if neither is a planned skill."""
    names = [skill]
    if match := _ESCO_IN_BRACKETS.search(skill):
        names.append(match.group(1))
    return next((by_name[_norm(n)] for n in names if _norm(n) in by_name), None)


def keep_plan_steps(plan: LearningPlan, skills: list[str], kind: str = "selected") -> LearningPlan:
    """One step per planned skill, named exactly as in skills (case-insensitive, trimmed, ESCO name in brackets);
    extra, translated-only or repeated steps are dropped. kind names the skills in the log ("selected", "missing")."""
    by_name = {_norm(s): s for s in skills}
    kept, seen = [], set()
    for i, step in enumerate(plan.steps, 1):
        label = _step_label(step.skill, by_name)
        if label is None or label in seen:
            # Position only: the step text is LLM output
            reason = f"repeats a {kind} skill" if label in seen else f"skill is not one of the {kind} skills"
            logger.warning("dropped plan step %d of %d: %s", i, len(plan.steps), reason, extra={"step": STEP})
            continue
        seen.add(label)
        kept.append(step.model_copy(update={"skill": label}))
    return plan.model_copy(update={"steps": kept})


def planned_evidence(
    analysis: AnalysisResult, skills: list[str], run_config: RunnableConfig | None = None
) -> dict[str, SkillEvidence]:
    """Evidence per planned skill: from the analysis, else searched now (e.g. an occupation picked in the chart)."""
    known = {_norm(e.skill): e for e in analysis.evidence if e.status != "unchecked"}
    open_skills = [s for s in skills if _norm(s) not in known]
    for entry in find_evidence(open_skills, analysis.occupation.occupation, run_config):
        known[_norm(entry.skill)] = entry
    return {s: known[_norm(s)] for s in skills}


def unplanned_skills(plan: LearningPlan, skills: list[str]) -> list[str]:
    """Planned skills without a step in the plan (in the given order)."""
    have = {_norm(step.skill) for step in plan.steps}
    return [s for s in skills if _norm(s) not in have]


def plan_input(
    analysis: AnalysisResult,
    focus_skills: list[str] | tuple[str, ...] = (),
    evidence: list[SkillEvidence] | None = None,
) -> dict:
    """The data the LLM gets. With focus_skills: only these missing skills (see focus_plan_skills), no nice-to-have.
    evidence: default analysis.evidence."""
    missing = analysis.gap.missing
    optional = analysis.gap.optional_missing[:MAX_OPTIONAL]
    if focus_skills:
        missing = focus_plan_skills(analysis, focus_skills)
        if not missing:
            raise ValueError("None of the selected skills is a missing skill.")
        optional = []
    by_skill = {_norm(e.skill): e for e in (analysis.evidence if evidence is None else evidence)}
    # Compact input: the full optional list can have hundreds of skills
    return {
        "target_role": analysis.target_role,
        "occupation": analysis.occupation.occupation,
        "match_score": analysis.occupation.match_score,
        "have": analysis.gap.have,
        "missing_required": missing,
        "missing_nice_to_have": optional,
        "evidence": [
            {"skill": s, "ads": [{"ad_id": a.ad_id, "quote": a.quote} for a in by_skill[_norm(s)].ads]}
            for s in missing if _norm(s) in by_skill and by_skill[_norm(s)].ads
        ],
    }


def create_learning_plan(
    analysis: AnalysisResult,
    language: str,
    run_config: RunnableConfig | None = None,
    focus_skills: list[str] | tuple[str, ...] = (),
) -> LearningPlan:
    """Plan for all missing skills, or only for focus_skills (a selection of analysis.gap.missing).

    Every plan keeps only one step per planned skill, named exactly as in the gap (focused: the selected skills,
    full: gap.missing); see unplanned_skills for skills the LLM left out. The evidence of a step comes from the
    search per skill (planned_evidence), not from the LLM.
    """
    missing = focus_plan_skills(analysis, focus_skills) if focus_skills else analysis.gap.missing
    evidence = planned_evidence(analysis, missing, run_config)
    data = plan_input(analysis, focus_skills, list(evidence.values()))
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

    plan = keep_plan_steps(plan, missing, kind="selected" if focus_skills else "missing")
    for step in plan.steps:
        found = evidence[step.skill]  # keep_plan_steps names every step exactly as in missing
        step.evidence_status, step.evidence_ads = found.status, found.ads
        step.evidence_ad_ids = [ad.ad_id for ad in found.ads]
        step.deliverables = [d.strip() for d in step.deliverables if d.strip()][:MAX_DELIVERABLES]
    return plan
