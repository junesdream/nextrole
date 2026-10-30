"""Tool: find required skills that the user's skills already cover (LLM, structured output)."""
import json

import openai
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel

from nextrole.prompts import SKILL_COVERAGE_STRICT_SYSTEM, SKILL_COVERAGE_SYSTEM
from nextrole.tools.cv_skills import invoke_structured


class CoveredSkill(BaseModel):
    required_skill: str  # skill from the required list
    covered_by: str      # user skill that covers it
    reason: str          # short explanation (for the UI)


class SkillCoverage(BaseModel):
    """Structured result (Pydantic)."""

    covered: list[CoveredSkill]


def check_skill_coverage(
    user_skills: list[str],
    required_skills: list[str],
    run_config: RunnableConfig | None = None,
    strict: bool = False,
) -> SkillCoverage:
    """strict (job ad comparison only): only direct synonyms or abbreviations count, no related tools."""
    if not user_skills or not required_skills:
        return SkillCoverage(covered=[])

    # Both lists go in the user message as JSON data
    data = json.dumps({"user_skills": user_skills, "required_skills": required_skills})
    messages = [SystemMessage(SKILL_COVERAGE_STRICT_SYSTEM if strict else SKILL_COVERAGE_SYSTEM), HumanMessage(data)]
    try:
        result = invoke_structured(SkillCoverage, messages, run_config, "check_skill_coverage")
    except openai.APIError as e:
        raise RuntimeError(
            f"LLM call for skill coverage failed ({type(e).__name__}): {e}"
        ) from e

    # Drop skills the LLM made up (not in the required list)
    required = set(required_skills)
    result.covered = [c for c in result.covered if c.required_skill in required]
    return result


if __name__ == "__main__":
    user = ["Python", "SQL", "React", "Git"]
    required = ["use query languages", "JavaScript", "use markup languages", "computer programming"]
    for c in check_skill_coverage(user, required).covered:
        print(f"{c.required_skill} <- {c.covered_by}: {c.reason}")
