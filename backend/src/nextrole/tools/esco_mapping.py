"""Tool: map free-text CV skills to the closest ESCO skill names."""
import openai
from pydantic import BaseModel

from nextrole import config
from nextrole.rag import retriever


class SkillMatch(BaseModel):
    """One CV skill mapped to ESCO; distance is the cosine distance, smaller = more similar."""

    cv_skill: str    # skill as extracted from the CV
    esco_skill: str  # closest ESCO skill, or cv_skill if no close match
    distance: float  # cosine distance, smaller = more similar
    matched: bool    # True if distance <= ESCO_MATCH_MAX_DISTANCE


class EscoMapping(BaseModel):
    """Structured result (Pydantic)."""

    matches: list[SkillMatch]


def map_to_esco(skills: list[str]) -> EscoMapping:
    if not skills:
        raise ValueError("Skill list must not be empty.")

    store = retriever.get_store(config.COLLECTION_SKILLS)
    # One embedding call for all skills instead of one per skill
    try:
        vectors = retriever.get_embeddings().embed_documents(skills)
    except openai.APIError as e:
        raise RuntimeError(
            f"Embedding API call for ESCO mapping failed ({type(e).__name__}): {e}"
        ) from e

    matches = []
    for skill, vector in zip(skills, vectors):
        # Local Chroma query, no API call; returns the cosine distance (smaller = more similar)
        results = store.similarity_search_by_vector_with_relevance_scores(vector, k=1)
        if not results:
            raise ValueError(f"No ESCO skill found for {skill!r}. Is the knowledge base built?")
        doc, distance = results[0]
        # Too far away: keep the original CV skill instead of a wrong ESCO skill
        matched = distance <= config.ESCO_MATCH_MAX_DISTANCE
        matches.append(SkillMatch(
            cv_skill=skill,
            esco_skill=doc.metadata["skill"] if matched else skill,
            distance=float(distance),
            matched=matched,
        ))
    return EscoMapping(matches=matches)


def normalized_skills(mapping: EscoMapping) -> list[str]:
    """Skill names to pass as user_skills to compute_skill_gap."""
    return [m.esco_skill for m in mapping.matches]


def skill_names(mapping: EscoMapping) -> dict[str, str]:
    """Every name of the user's skills (ESCO and own wording) -> own wording, for skill_match."""
    names = {m.esco_skill: m.cv_skill for m in mapping.matches}
    return names | {m.cv_skill: m.cv_skill for m in mapping.matches}


if __name__ == "__main__":
    cv_skills = ["REST APIs", "Python", "FastAPI", "SQL", "PostgreSQL", "Docker", "React"]
    for m in map_to_esco(cv_skills).matches:
        print(f"{m.cv_skill} -> {m.esco_skill} (distance {m.distance:.3f}, matched={m.matched})")
