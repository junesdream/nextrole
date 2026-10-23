"""Multi-language search: translate the question to English, then multi-query search."""
import openai
from langchain_core.documents import Document
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel

from nextrole import config
from nextrole.monitoring import with_step
from nextrole.prompts import QUERY_TRANSLATION_SYSTEM
from nextrole.rag import retriever
from nextrole.rag.hybrid import hybrid_search
from nextrole.tools.cv_skills import get_llm


class QueryPlan(BaseModel):
    """Structured result (Pydantic)."""

    language: str        # detected language code, e.g. "de"
    english_query: str   # the question translated to English
    variants: list[str]  # extra English search queries


def plan_query(question: str, run_config: RunnableConfig | None = None) -> QueryPlan:
    if not question or not question.strip():
        raise ValueError("Question must not be empty.")

    llm = get_llm().with_structured_output(QueryPlan)
    messages = [SystemMessage(QUERY_TRANSLATION_SYSTEM), HumanMessage(question)]
    try:
        plan = llm.invoke(messages, config=with_step(run_config, "plan_query"))
    except openai.APIError as e:
        raise RuntimeError(
            f"LLM call for query translation failed ({type(e).__name__}): {e}"
        ) from e

    # Guard against codes outside the supported list
    if plan.language not in config.SUPPORTED_LANGUAGES:
        plan.language = "en"
    return plan


def multi_query_search(
    collection_name: str,
    question: str,
    k: int = 4,
    metadata_filter: dict | None = None,
    run_config: RunnableConfig | None = None,
    hybrid: bool = False,
) -> tuple[QueryPlan, list[tuple[Document, float]]]:
    """hybrid=False: score = distance (lower = better); hybrid=True: score = RRF (bigger = better)."""
    plan = plan_query(question, run_config)
    search = hybrid_search if hybrid else retriever.search

    # Search with every query; keep the best score per unique chunk,
    # for job_postings per ad_id (one ad can have several chunks)
    per_ad = collection_name == config.COLLECTION_JOBS
    best: dict[str | int, tuple[Document, float]] = {}
    for query in [plan.english_query, *plan.variants]:
        for doc, score in search(collection_name, query, k, metadata_filter):
            key = int(doc.metadata["ad_id"]) if per_ad else doc.page_content
            if key not in best or (score > best[key][1] if hybrid else score < best[key][1]):
                best[key] = (doc, score)

    ranked = sorted(best.values(), key=lambda pair: pair[1], reverse=hybrid)
    return plan, ranked[:k]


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
