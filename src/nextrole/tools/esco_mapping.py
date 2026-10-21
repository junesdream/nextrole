"""Tool: map free-text CV skills to the closest ESCO skill names."""
from pydantic import BaseModel

from nextrole import config
from nextrole.rag import retriever


class SkillMatch(BaseModel):
    cv_skill: str    # skill as extracted from the CV
    esco_skill: str  # closest ESCO skill, or cv_skill if no close match
    score: float     # Chroma distance (lower = more similar)
    matched: bool    # True if score <= ESCO_MATCH_MAX_DISTANCE


class EscoMapping(BaseModel):
    """Structured result (Pydantic)."""

    matches: list[SkillMatch]


def map_to_esco(skills: list[str]) -> EscoMapping:
    if not skills:
        raise ValueError("Skill list must not be empty.")

    matches = []
    for skill in skills:
        results = retriever.search(config.COLLECTION_SKILLS, skill, k=1)
        if not results:
            raise ValueError(f"No ESCO skill found for {skill!r}. Is the knowledge base built?")
        doc, score = results[0]
        # Too far away: keep the original CV skill instead of a wrong ESCO skill
        matched = score <= config.ESCO_MATCH_MAX_DISTANCE
        matches.append(SkillMatch(
            cv_skill=skill,
            esco_skill=doc.metadata["skill"] if matched else skill,
            score=float(score),
            matched=matched,
        ))
    return EscoMapping(matches=matches)


def normalized_skills(mapping: EscoMapping) -> list[str]:
    """Skill names to pass as user_skills to compute_skill_gap."""
    return [m.esco_skill for m in mapping.matches]


if __name__ == "__main__":
    cv_skills = ["REST APIs", "Python", "FastAPI", "SQL", "PostgreSQL", "Docker", "React"]
    for m in map_to_esco(cv_skills).matches:
        print(f"{m.cv_skill} -> {m.esco_skill} ({m.score:.3f}, matched={m.matched})")
