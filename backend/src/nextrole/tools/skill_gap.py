"""Tool: compare user skills with required and optional skills."""

from pydantic import BaseModel


class SkillGap(BaseModel):
    """Structured result (Pydantic)."""

    have: list[str]              # skills the user already has
    missing: list[str]           # required skills the user still needs
    optional_missing: list[str]  # nice-to-have skills the user does not have


def _normalize(skills: list[str]) -> list[str]:
    # lowercase + strip, so "Python " and "python" count as the same
    return [s.strip().lower() for s in skills]


def compute_skill_gap(
    user_skills: list[str],
    required_skills: list[str],
    optional_skills: list[str] | None = None,
) -> SkillGap:
    user = set(_normalize(user_skills))
    required = _normalize(required_skills)
    optional = _normalize(optional_skills or [])

    have = [s for s in dict.fromkeys(required + optional) if s in user]
    missing = [s for s in required if s not in user]
    optional_missing = [s for s in optional if s not in user]
    return SkillGap(have=have, missing=missing, optional_missing=optional_missing)


if __name__ == "__main__":
    print(compute_skill_gap(["Python", "SQL "], ["python", "docker", "sql"], ["aws", "python"]))