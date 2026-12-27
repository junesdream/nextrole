"""Match the user's skills with required skills: equal names first, then embedding similarity."""
from typing import Literal

import numpy as np
import openai
from pydantic import BaseModel

from nextrole import config
from nextrole.rag import embedding_cache


class MatchedSkill(BaseModel):
    """Which of the user's skills counts for which required skill."""

    required_skill: str  # as written in the required / optional list
    user_skill: str      # the user's own skill
    method: Literal["exact", "similar"]
    similarity: float    # cosine similarity of the embeddings; 1.0 for equal names


def _key(name: str) -> str:
    return name.strip().lower()  # as compute_skill_gap compares


def as_names(user_skills: dict[str, str] | list[str | None]) -> dict[str, str]:
    """Name to match -> the user's own skill. A plain list is its own wording. Drops None and empty names."""
    pairs = user_skills.items() if isinstance(user_skills, dict) else [(s, s) for s in user_skills]
    return {name.strip(): own.strip() for name, own in pairs if name and name.strip()}


def similarities(first: list[str], second: list[str]) -> np.ndarray:
    """Cosine similarity of every name in first (rows) with every name in second (columns).

    Both lists must not be empty. One embedding call for all names that are not cached.
    """
    vectors = embedding_cache.embed([name.strip() for name in first + second])
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    unit = vectors / np.where(norms == 0, 1, norms)
    return unit[:len(first)] @ unit[len(first):].T


def match_skills(
    user_skills: dict[str, str] | list[str | None],
    required_skills: list[str],
    aliases: dict[str, str] | None = None,
) -> list[MatchedSkill]:
    """One entry per required skill that a user skill matches, in the order of required_skills.

    aliases: required skill -> second name that counts only if a user skill equals it (the ESCO
    name of a job ad skill). Raises RuntimeError if the embedding call fails.
    """
    names = as_names(user_skills)
    by_key: dict[str, str] = {}
    for name, own in names.items():
        by_key.setdefault(_key(name), own)
    required = list({_key(s): s for s in required_skills if s.strip()}.values())

    found: dict[str, MatchedSkill] = {}
    for skill in required:
        own = by_key.get(_key(skill)) or by_key.get(_key((aliases or {}).get(skill, "")))
        if own:
            found[skill] = MatchedSkill(required_skill=skill, user_skill=own, method="exact", similarity=1.0)

    open_skills = [skill for skill in required if skill not in found]
    if open_skills and names:
        user_names = list(names)
        try:
            scores = similarities(open_skills, user_names)
        except openai.APIError as e:
            raise RuntimeError(f"Embedding API call for skill matching failed ({type(e).__name__}): {e}") from e
        for skill, row in zip(open_skills, scores, strict=True):
            best = int(row.argmax())
            if row[best] >= config.SKILL_MATCH_MIN_SIMILARITY:
                found[skill] = MatchedSkill(
                    required_skill=skill,
                    user_skill=names[user_names[best]],
                    method="similar",
                    similarity=round(float(row[best]), 3),
                )
    return [found[skill] for skill in required if skill in found]


def unmatched(skills: list[str], matches: list[MatchedSkill]) -> list[str]:
    """The skills without a match."""
    matched = {_key(m.required_skill) for m in matches}
    return [s for s in skills if _key(s) not in matched]
