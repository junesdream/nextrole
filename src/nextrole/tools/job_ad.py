"""Tool: compare the user's skills with ONE job ad pasted by the user (LLM extraction, ESCO mapping, skill gap)."""
import re

import openai
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel, Field

from nextrole import config
from nextrole.guard import check_user_input
from nextrole.prompts import EXTRACT_JOB_AD_SYSTEM
from nextrole.tools.cv_skills import invoke_structured
from nextrole.tools.esco_mapping import map_to_esco
from nextrole.tools.skill_coverage import check_skill_coverage
from nextrole.tools.skill_gap import compute_skill_gap

# Line before an uploaded job ad in a chat message (ui/file_text.job_ad_message: question first, then the ad)
JOB_AD_PREFIX = "Job ad (from"
_JOB_AD_LINE_RE = re.compile(r"^" + re.escape(JOB_AD_PREFIX) + r" .*\):$", re.MULTILINE)


def is_job_ad_message(text: str) -> bool:
    """True if the user's chat message contains a job ad: an uploaded file ("Job ad (from ...):" line) or long text."""
    text = (text or "").strip()
    return bool(_JOB_AD_LINE_RE.search(text)) or len(text) > config.JOB_AD_MIN_CHARS


def clean_user_skills(user_skills: list[str | None]) -> list[str]:
    """Drop None and empty names (the model sometimes passes None for CV skills without an ESCO match)."""
    return list(dict.fromkeys(s.strip() for s in user_skills if s and s.strip()))


class JobAdSkills(BaseModel):
    """Structured result (Pydantic). The field descriptions go to the LLM with the schema."""

    title: str | None = Field(None, description="Job title as written in the ad, or null if there is none.")
    # Not "required": a field with the name of the JSON Schema keyword came back empty (gpt-5-mini via OpenRouter)
    must_have: list[str] = Field(
        description="All skills of the ad (requirements and tasks) that are not marked as optional: "
        "one skill per item, short skill names in English (translated if needed)."
    )
    nice_to_have: list[str] = Field(
        description="Only skills the ad explicitly marks as optional (e.g. idealerweise, wünschenswert, von Vorteil, "
        "nice to have, ideally, preferred): one skill per item, short skill names in English."
    )


class AdSkill(BaseModel):
    """One extracted ad skill and the name it is matched by."""

    ad_skill: str   # name from the extraction
    name: str       # ESCO label if matched, else ad_skill: used only for matching
    matched: bool   # ESCO match found
    required: bool  # label from the extraction (required unless the ad marks it optional)


class JobAdComparison(BaseModel):
    """Structured result (Pydantic)."""

    title: str | None
    have: list[str]                  # ad skills the user already has (extracted ad names, not ESCO labels)
    missing_required: list[str]      # required ad skills the user still needs
    missing_nice_to_have: list[str]  # nice-to-have ad skills the user does not have
    coverage: list[dict]             # required ad skills covered by a user skill (strict check), with reasons
    ad_skills: list[AdSkill]         # every extracted skill with its ESCO name


def check_ad_text(ad_text: str) -> None:
    """Raises ValueError if the ad is empty, too long or blocked by the input guard."""
    if not ad_text or not ad_text.strip():
        raise ValueError("Job ad text must not be empty.")
    if len(ad_text) > config.MAX_AD_CHARS:
        raise ValueError(f"Job ad is too long ({len(ad_text)} chars, max {config.MAX_AD_CHARS}).")
    guard = check_user_input(ad_text, max_chars=config.MAX_AD_CHARS)
    if not guard.ok:
        raise ValueError(f"Job ad blocked by the input guard: {guard.reason}")


def extract_job_ad_skills(ad_text: str, run_config: RunnableConfig | None = None) -> JobAdSkills:
    check_ad_text(ad_text)
    # Ad goes in the user message only; the system prompt says to treat it as data
    messages = [SystemMessage(EXTRACT_JOB_AD_SYSTEM), HumanMessage(ad_text)]
    try:
        return invoke_structured(JobAdSkills, messages, run_config, "extract_job_ad_skills")
    except openai.APIError as e:
        raise RuntimeError(
            f"LLM call for job ad extraction failed ({type(e).__name__}): {e}"
        ) from e


def map_ad_skills(ad: JobAdSkills) -> list[AdSkill]:
    """Every extracted skill with its matching name. ESCO only normalizes names: a skill without
    a match keeps its extracted name and is never dropped; the required label is kept."""
    labeled = [(s.strip(), True) for s in ad.must_have] + [(s.strip(), False) for s in ad.nice_to_have]
    labeled = [(name, required) for name, required in labeled if name]
    if not labeled:
        return []
    mapping = map_to_esco([name for name, _ in labeled])  # one embedding call for all skills
    return [
        AdSkill(ad_skill=name, name=m.esco_skill if m.matched else name, matched=m.matched, required=required)
        for (name, required), m in zip(labeled, mapping.matches, strict=True)
    ]


def _unique_ad_skills(ad_skills: list[AdSkill]) -> list[AdSkill]:
    """One entry per ad skill name (case-insensitive, as compute_skill_gap compares); required comes first, so it wins."""
    seen = set()
    unique = []
    for skill in ad_skills:
        if skill.ad_skill.lower() not in seen:
            seen.add(skill.ad_skill.lower())
            unique.append(skill)
    return unique


def compare_with_job_ad(
    ad_text: str,
    user_skills: list[str | None],
    run_config: RunnableConfig | None = None,
) -> JobAdComparison:
    """Skill gap of the user's ESCO skills against the required and nice-to-have skills of one job ad."""
    user_skills = clean_user_skills(user_skills)
    ad = extract_job_ad_skills(ad_text, run_config)
    ad_skills = map_ad_skills(ad)
    if not ad_skills:
        raise ValueError("No skills found in the job ad.")

    # The result lists use the extracted ad names; ESCO names are only used for matching
    skills = _unique_ad_skills(ad_skills)
    required = [s.ad_skill for s in skills if s.required]
    nice_to_have = [s.ad_skill for s in skills if not s.required]

    # 1. Name match: a user skill equals the ad skill or its ESCO name
    user_keys = {u.lower() for u in user_skills}
    name_matched = [s.ad_skill for s in skills if {s.ad_skill.lower(), s.name.lower()} & user_keys]
    # 2. Strict coverage for the other required skills: direct synonyms / abbreviations only, no related tools
    open_required = [name for name in required if name not in name_matched]
    coverage = check_skill_coverage(user_skills, open_required, run_config, strict=True)
    gap = compute_skill_gap(name_matched + [c.required_skill for c in coverage.covered], required, nice_to_have)

    original = {s.ad_skill.lower(): s.ad_skill for s in skills}  # compute_skill_gap returns lowercase names
    return JobAdComparison(
        title=ad.title,
        have=[original[k] for k in gap.have],
        missing_required=[original[k] for k in gap.missing],
        missing_nice_to_have=[original[k] for k in gap.optional_missing],
        coverage=coverage.model_dump()["covered"],
        ad_skills=ad_skills,
    )
