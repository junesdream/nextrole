"""Query the Chroma knowledge base built by pipeline/ingest.py."""
import openai
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_openai import OpenAIEmbeddings

from nextrole import config
from nextrole.runtime import get_api_key


def get_embeddings() -> OpenAIEmbeddings:
    """The one embedding setup for ingest and search, so query and document vectors match (for every LLM)."""
    return OpenAIEmbeddings(
        model=config.EMBEDDING_MODEL,
        base_url=config.OPENROUTER_BASE_URL,
        api_key=get_api_key(),
        check_embedding_ctx_length=False,
        chunk_size=config.EMBEDDING_BATCH_SIZE,  # texts per API request, not text chunking
    )


class _SessionEmbeddings(Embeddings):
    """get_embeddings() at the first embedding call, so local reads of a store need no API key."""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return get_embeddings().embed_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        return get_embeddings().embed_query(text)


def get_store(collection_name: str) -> Chroma:
    return Chroma(
        collection_name=collection_name,
        embedding_function=_SessionEmbeddings(),
        persist_directory=str(config.CHROMA_DIR),
    )


def search(
    collection_name: str,
    query: str,
    k: int = 4,
    metadata_filter: dict | None = None,
) -> list[tuple[Document, float]]:
    """Return the k closest docs with their distance (lower = more similar)."""
    store = get_store(collection_name)
    try:
        return store.similarity_search_with_score(query, k=k, filter=metadata_filter)
    except openai.APIError as e:
        raise RuntimeError(
            f"Embedding API call failed for query {query!r} ({type(e).__name__}): {e}"
        ) from e


def _print_results(results: list[tuple[Document, float]]) -> None:
    for doc, score in results:
        label = doc.metadata.get("esco_label", "-")
        print(f"  [{score:.3f}] {label}: {doc.page_content[:80]!r}")


if __name__ == "__main__":
    query = "Python developer with cloud experience"

    print(f"Search in '{config.COLLECTION_JOBS}': {query!r}")
    _print_results(search(config.COLLECTION_JOBS, query))

    print("\nSame search, filtered to esco_label='Systems analysts'")
    _print_results(search(
        config.COLLECTION_JOBS,
        query,
        metadata_filter={"esco_label": "Systems analysts"},
    ))

