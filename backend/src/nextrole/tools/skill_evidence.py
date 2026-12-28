"""Job ad evidence per missing skill, from the ads of the matched occupation.

Nice-to-have skills only get a count of the ads that name them (mentioned_skills, no API call).

For the evidence:
1. Keyword: every ad whose text names the skill (no API call).
2. Only for skills without such an ad: the closest ads by vector and BM25 search, checked by the LLM
   in one call. A match counts only with a quote that is really in the ad.
"""
import json
import re
from typing import Literal, NamedTuple

import openai
import pandas as pd
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel

from nextrole import config
from nextrole.llm import invoke_structured
from nextrole.prompts import EVIDENCE_SYSTEM
from nextrole.rag import embedding_cache, retriever
from nextrole.rag.hybrid import bm25_search, rrf_merge
from nextrole.text_utils import parse_skills, shorten_preview
from nextrole.tools.job_search import SNIPPET_CHARS, JobHit, JobSearchResult

STEP = "verify_evidence"
MIN_QUOTE_CHARS = 10  # shorter LLM quotes prove nothing
_QUALIFIER = re.compile(r"\s*\([^()]*\)\s*$")  # "python (computer programming)"
_SENTENCE_END = re.compile(r"[.!?](?=\s)|\n")
_FIRST_WORD = re.compile(r"[^\s(]*")


class AdEvidence(BaseModel):
    """One ad that mentions a skill."""

    ad_id: int
    quote: str  # from the ad text
    method: Literal["keyword", "verified"]  # skill named in the ad, or other words checked by the LLM


# "none": searched, no ad found. "unchecked": only the free keyword search ran and found nothing
EvidenceStatus = Literal["found", "none", "unchecked"]


class SkillEvidence(BaseModel):
    skill: str
    status: EvidenceStatus
    ads: list[AdEvidence] = []


class MentionedSkill(BaseModel):
    skill: str
    ad_count: int  # ads of the occupation that name the skill


class Ad(NamedTuple):
    text: str
    skills: set[str]  # ESCO skills the dataset lists for the ad, lowercase


class Mention(BaseModel):
    skill: str
    ad_id: int
    quote: str


class Mentions(BaseModel):
    """LLM output of the check."""

    mentions: list[Mention]


def role_ads(occupation: str) -> dict[int, Ad]:
    """All JobSet ads of the occupation by ad_id (row index in the CSV, as in the ingest)."""
    df = pd.read_csv(config.JOBSET_CSV)
    ads = df[df["esco_label"] == occupation]
    return {
        int(i): Ad(str(text), {s.lower() for s in parse_skills(skills)})
        for i, text, skills in zip(ads.index, ads["job_ad"], ads["esco_skills"], strict=True)
    }


def _patterns(skill: str) -> list[re.Pattern]:
    """Whole-word patterns of the skill name, also without a qualifier in brackets."""
    words = r"\s+".join(map(re.escape, skill.split()))
    patterns = [re.compile(rf"(?<![\w&]){words}(?![\w+#&])", re.IGNORECASE)]
    short = _QUALIFIER.sub("", skill).strip()
    if short != skill and len(short) >= 3:
        # Capitalized or all caps only, so that the adjective "swift" is not the language Swift
        forms = "|".join(map(re.escape, (short.capitalize(), short.upper())))
        patterns.append(re.compile(rf"(?<![\w&])(?:{forms})(?![\w+#&])"))
    return patterns


def _sentence(text: str, match: re.Match) -> str:
    """The sentence around the match, shortened for display."""
    start = max((end.end() for end in _SENTENCE_END.finditer(text, 0, match.start())), default=0)
    end_match = _SENTENCE_END.search(text, match.end())
    end = end_match.end() if end_match else len(text)
    lead = config.EVIDENCE_QUOTE_CHARS // 2
    prefix = ""
    if match.start() - start > lead:  # long sentence: start a few words before the skill
        space = text.find(" ", match.start() - lead, match.start())
        start = space + 1 if space != -1 else match.start()
        prefix = "…"
    return shorten_preview(prefix + " ".join(text[start:end].split()), config.EVIDENCE_QUOTE_CHARS)[0]


def _keyword_ads(skill: str, ads: dict[int, Ad]) -> list[AdEvidence]:
    """Ads whose text names the skill; those the dataset also lists for it come first."""
    patterns = _patterns(skill)
    found: list[AdEvidence] = []
    for ad_id in sorted(ads, key=lambda i: (skill.lower() not in ads[i].skills, i)):
        text = ads[ad_id].text
        match = next((m for p in patterns if (m := p.search(text))), None)
        if match:
            found.append(AdEvidence(ad_id=ad_id, quote=_sentence(text, match), method="keyword"))
        if len(found) == config.EVIDENCE_ADS_PER_SKILL:
            break
    return found


def mentioned_skills(skills: list[str], occupation: str) -> list[MentionedSkill]:
    """The skills that ads of the occupation name (whole words, no API call), most ads first.
    Skills that no ad names are left out."""
    if not skills:
        return []
    texts = [(ad.text, ad.text.lower()) for ad in role_ads(occupation).values()]
    found = []
    for skill in skills:
        patterns = _patterns(skill)
        # Cheap check first: the patterns are slow, and there can be hundreds of skills
        first = _FIRST_WORD.match(skill).group().lower()
        count = sum(first in lowered and any(p.search(text) for p in patterns) for text, lowered in texts)
        if count:
            found.append(MentionedSkill(skill=skill, ad_count=count))
    return sorted(found, key=lambda m: m.ad_count, reverse=True)


def semantic_candidates(skills: list[str], occupation: str, ads: dict[int, Ad]) -> dict[str, list[int]]:
    """Ads of the occupation that may mention a skill in other words: vector and BM25 search (RRF),
    ads the dataset lists for the skill first. One embedding call for all skills (cached)."""
    try:
        vectors = embedding_cache.embed(skills)
    except openai.APIError as e:
        raise RuntimeError(f"Embedding API call for job ad evidence failed ({type(e).__name__}): {e}") from e

    store = retriever.get_store(config.COLLECTION_JOBS_AGENT)
    where = {"esco_label": occupation}
    candidates = {}
    for skill, vector in zip(skills, vectors, strict=True):
        near = store.similarity_search_by_vector_with_relevance_scores(
            vector.tolist(), k=config.EVIDENCE_SEARCH_K, filter=where
        )
        words = bm25_search(config.COLLECTION_JOBS_AGENT, skill, config.EVIDENCE_SEARCH_K, where)
        ranked = rrf_merge([[int(doc.metadata["ad_id"]) for doc, _ in hits] for hits in (near, words)])
        known = sorted((i for i in ranked if i in ads), key=lambda i: skill.lower() not in ads[i].skills)
        candidates[skill] = known[:config.EVIDENCE_CANDIDATES]
    return candidates


def _verify(
    candidates: dict[str, list[int]], ads: dict[int, Ad], run_config: RunnableConfig | None
) -> dict[str, list[AdEvidence]]:
    """One LLM call for all skills; each ad text is sent once."""
    ad_ids = sorted({i for ids in candidates.values() for i in ids})
    data = {
        "skills": [{"skill": skill, "ad_ids": ids} for skill, ids in candidates.items()],
        "ads": {i: ads[i].text for i in ad_ids},
    }
    messages = [SystemMessage(EVIDENCE_SYSTEM), HumanMessage(json.dumps(data, ensure_ascii=False))]
    try:
        result = invoke_structured(Mentions, messages, run_config, STEP)
    except openai.APIError as e:
        raise RuntimeError(f"LLM call for job ad evidence failed ({type(e).__name__}): {e}") from e

    by_key = {skill.lower(): skill for skill in candidates}
    found: dict[str, list[AdEvidence]] = {}
    for mention in result.mentions:
        skill = by_key.get(mention.skill.strip().lower())
        if not skill or mention.ad_id not in candidates[skill]:
            continue
        quote = " ".join(mention.quote.split())
        text = " ".join(ads[mention.ad_id].text.split())
        if len(quote) < MIN_QUOTE_CHARS or quote.casefold() not in text.casefold():
            continue  # not from this ad
        entries = found.setdefault(skill, [])
        if len(entries) < config.EVIDENCE_ADS_PER_SKILL and all(e.ad_id != mention.ad_id for e in entries):
            short = shorten_preview(quote, config.EVIDENCE_QUOTE_CHARS)[0]
            entries.append(AdEvidence(ad_id=mention.ad_id, quote=short, method="verified"))
    return found


def keyword_evidence(skills: list[str], occupation: str) -> list[SkillEvidence]:
    """No API call (occupation comparisons, saved pages): literal mentions only, the rest is "unchecked"."""
    if not skills:
        return []
    ads = role_ads(occupation)
    found = {skill: _keyword_ads(skill, ads) for skill in skills}
    return [SkillEvidence(skill=s, status="found" if a else "unchecked", ads=a) for s, a in found.items()]


def find_evidence(
    skills: list[str],
    occupation: str,
    run_config: RunnableConfig | None = None,
    ads: dict[int, Ad] | None = None,
) -> list[SkillEvidence]:
    """One entry per skill. Raises RuntimeError if an API call fails, so "none" always means searched."""
    if not skills:
        return []
    ads = role_ads(occupation) if ads is None else ads
    found = {skill: _keyword_ads(skill, ads) for skill in skills}
    open_skills = [skill for skill, hits in found.items() if not hits]
    if open_skills:
        candidates = {s: ids for s, ids in semantic_candidates(open_skills, occupation, ads).items() if ids}
        if candidates:
            found |= _verify(candidates, ads, run_config)
    return [SkillEvidence(skill=s, status="found" if a else "none", ads=a) for s, a in found.items()]


def search_evidence(
    skills: list[str], occupation: str, role: str, run_config: RunnableConfig | None = None
) -> tuple[list[SkillEvidence], JobSearchResult]:
    """Evidence for the analysis, plus the cited ads as its sources."""
    ads = role_ads(occupation) if skills else {}
    evidence = find_evidence(skills, occupation, run_config, ads)
    cited = dict.fromkeys(ad.ad_id for entry in evidence for ad in entry.ads)
    hits = [
        JobHit(ad_id=i, esco_label=occupation, snippet=shorten_preview(ads[i].text, SNIPPET_CHARS)[0])
        for i in cited
    ]
    return evidence, JobSearchResult(query=role, hits=hits)
