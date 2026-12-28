"""Multi-language search: translate the question to English, then multi-query search."""
import openai
from langchain_core.documents import Document
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel

from nextrole import config
from nextrole.llm import invoke_structured
from nextrole.prompts import QUERY_TRANSLATION_SYSTEM
from nextrole.rag import retriever
from nextrole.rag.hybrid import hybrid_search


class QueryPlan(BaseModel):
    """Structured result (Pydantic)."""

    language: str        # detected language code, e.g. "de"
    english_query: str   # the question translated to English
    variants: list[str]  # extra English search queries
    # The question tries to change the assistant (any language), see guard.check_model_flag.
    # Default None: strict output schemas drop a None default and so require the field from the model
    injection_attempt: bool | None = None


def plan_query(question: str, run_config: RunnableConfig | None = None) -> QueryPlan:
    if not question or not question.strip():
        raise ValueError("Question must not be empty.")

    messages = [SystemMessage(QUERY_TRANSLATION_SYSTEM), HumanMessage(question)]
    try:
        plan = invoke_structured(QueryPlan, messages, run_config, "plan_query")
    except openai.APIError as e:
        raise RuntimeError(
            f"LLM call for query translation failed ({type(e).__name__}): {e}"
        ) from e

    # Guard against codes outside the supported list
    if plan.language not in config.SUPPORTED_LANGUAGES:
        plan.language = "en"
    return plan


def multi_query_search(
    collection_name: str | list[str],
    question: str,
    k: int = 4,
    metadata_filter: dict | None = None,
    run_config: RunnableConfig | None = None,
    hybrid: bool = False,
) -> tuple[QueryPlan, list[tuple[Document, float]]]:
    """hybrid=False: score = distance (lower = better); hybrid=True: score = RRF (bigger = better).

    Several collections (e.g. JobSet + live ads): the top k of each, in the given order. Scores are not
    comparable across collections (different ad length and language), so they are not merged.
    """
    plan = plan_query(question, run_config)
    search = hybrid_search if hybrid else retriever.search
    names = [collection_name] if isinstance(collection_name, str) else collection_name

    results: list[tuple[Document, float]] = []
    for name in names:
        # Search with every query; keep the best score per unique chunk,
        # for job_postings per ad_id (one ad can have several chunks), for live ads per slug
        per_ad = name == config.COLLECTION_JOBS
        best: dict[str | int, tuple[Document, float]] = {}
        for query in [plan.english_query, *plan.variants]:
            for doc, score in search(name, query, k, metadata_filter):
                if doc.metadata.get("slug"):
                    key = doc.metadata["slug"]
                else:
                    key = int(doc.metadata["ad_id"]) if per_ad else doc.page_content
                if key not in best or (score > best[key][1] if hybrid else score < best[key][1]):
                    best[key] = (doc, score)
        ranked = sorted(best.values(), key=lambda pair: pair[1], reverse=hybrid)
        results.extend(ranked[:k])
    return plan, results


if __name__ == "__main__":
    questions = [
        "Welche Skills brauche ich als Webentwickler?",
        "¿Qué habilidades necesito para trabajar como administrador de sistemas?",
        "Quali competenze servono per diventare data scientist?",
    ]
    for question in questions:
        plan, hits = multi_query_search(config.COLLECTION_JOBS, question)
        print(f"\n{question}")
        print(f"  language: {plan.language}")
        print(f"  english_query: {plan.english_query}")
        print(f"  variants: {plan.variants}")
        for doc, score in hits[:3]:
            print(f"  [{score:.3f}] {doc.metadata.get('esco_label', '-')}")
