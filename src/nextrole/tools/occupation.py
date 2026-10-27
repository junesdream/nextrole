"""Tool: find the best-matching occupation and its required/optional skills."""
from collections import Counter

import pandas as pd
from pydantic import BaseModel

from nextrole import config
from nextrole.pipeline.ingest import parse_skills
from nextrole.rag import retriever
from nextrole.rag.hybrid import hybrid_search


class OccupationRequirements(BaseModel):
    """Structured result (Pydantic)."""

    query: str             # the role the user asked for
    occupation: str        # matched esco_label
    esco_id: int
    match_score: float     # share of search hits with this label (0-1)
    ad_count: int          # number of ads for this occupation
    required: list[str]    # share >= REQUIRED_SKILL_SHARE, highest share first
    optional: list[str]    # all other skills, highest share first
    votes: dict[str, int]  # esco_label -> number of search hits (for the UI)


def majority_vote(labels: list[str]) -> tuple[str, float, Counter]:
    """Most common esco_label of ranked search hits, its share (0-1) and all votes.

    Counter keeps hit order, so ties go to the label with the best-ranked hit.
    """
    votes = Counter(labels)
    label, label_votes = votes.most_common(1)[0]
    return label, label_votes / len(labels), votes


def match_hits(requirements: OccupationRequirements) -> str:
    """Explains the occupation match: "N of M search hits for your target role belong to this occupation"."""
    hits = requirements.votes.get(requirements.occupation, 0)
    return f"{hits} of {sum(requirements.votes.values())} search hits for your target role belong to this occupation"


def get_occupation_requirements(role: str) -> OccupationRequirements:
    if not role or not role.strip():
        raise ValueError("Role must not be empty.")

    # a) majority vote over the closest job ads (1 ad = 1 vote with full ads)
    search = hybrid_search if config.USE_HYBRID_FOR_ANALYSIS else retriever.search
    results = search(config.COLLECTION_JOBS_AGENT, role.strip(), k=20)
    if not results:
        raise ValueError(f"No occupation found for role {role!r}. Is the knowledge base built?")
    label, score, votes = majority_vote([doc.metadata["esco_label"] for doc, _ in results])
    doc = next(doc for doc, _ in results if doc.metadata["esco_label"] == label)

    # b) - e) from all ads of that occupation
    requirements = requirements_for_occupation(label, role, dict(votes))
    return requirements.model_copy(update={"esco_id": int(doc.metadata["esco_id"]), "match_score": float(score)})


def requirements_for_occupation(label: str, query: str, votes: dict[str, int]) -> OccupationRequirements:
    """Required / optional skills of a known occupation from all its JobSet ads (no search, no API call).

    Also used for an occupation the user clicked in the votes chart; match_score = its share of the votes.
    """
    # b) all ads of that occupation
    df = pd.read_csv(config.JOBSET_CSV)
    ads = df[df["esco_label"] == label]
    if ads.empty:
        raise ValueError(f"No ads found for occupation {label!r} in {config.JOBSET_CSV}.")

    # c) + d) share of ads that mention each skill (counted once per ad)
    counts = Counter(s for value in ads["esco_skills"] for s in set(parse_skills(value)))
    shares = {skill: n / len(ads) for skill, n in counts.items()}
    ranked = sorted(shares, key=shares.get, reverse=True)

    # e) split by threshold
    total = sum(votes.values())
    return OccupationRequirements(
        query=query,
        occupation=label,
        esco_id=int(next(iter(ads["esco_id"]))),
        match_score=votes.get(label, 0) / total if total else 0.0,
        ad_count=len(ads),
        required=[s for s in ranked if shares[s] >= config.REQUIRED_SKILL_SHARE],
        optional=[s for s in ranked if shares[s] < config.REQUIRED_SKILL_SHARE],
        votes=votes,
    )


if __name__ == "__main__":
    for role in ["AI Engineer", "Web developer"]:
        r = get_occupation_requirements(role)
        print(f"\n{role!r} -> {r.occupation} (score {r.match_score:.3f}, {r.ad_count} ads)")
        print(f"  required: {len(r.required)}, optional: {len(r.optional)}")
        print(f"  top 10 required: {r.required[:10]}")
