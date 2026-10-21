"""Build the Chroma knowledge base (job_postings, skills, occupations) from JobSet."""
import sys
from collections import Counter

import openai
import pandas as pd
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_openai import OpenAIEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

from nextrole import config

SHORT_AD_CHARS = 200


def parse_skills(value) -> list[str]:
    """esco_skills is one comma-separated string, e.g. 'Python, database, Scala'."""
    if pd.isna(value):
        return []
    return [s.strip() for s in str(value).split(",") if s.strip()]


def load_data() -> pd.DataFrame:
    df = pd.read_csv(config.JOBSET_CSV)
    print(f"Loaded {len(df)} ads from {config.JOBSET_CSV}")
    print(f"esco_skills example (raw): {df['esco_skills'].iloc[0][:120]!r}...")

    df["skills"] = df["esco_skills"].apply(parse_skills)
    # esco_id is read as float (e.g. 2512.0) -> store as int
    df["esco_id"] = df["esco_id"].astype(int)
    return df


def report_short_ads(df: pd.DataFrame) -> None:
    """Show very short ads for manual review; they are kept."""
    short = df[df["job_ad"].str.len() < SHORT_AD_CHARS]
    print(f"\nAds shorter than {SHORT_AD_CHARS} chars: {len(short)} (kept)")
    for idx, row in short.iterrows():
        print(f"  [{idx}] {row['esco_label']}: {row['job_ad']!r}")


def build_job_docs(df: pd.DataFrame) -> list[Document]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=config.CHUNK_SIZE, chunk_overlap=config.CHUNK_OVERLAP
    )
    docs = []
    for idx, row in df.iterrows():
        for i, chunk in enumerate(splitter.split_text(row["job_ad"])):
            # Chroma metadata must be str/int/float (no lists)
            docs.append(Document(
                page_content=chunk,
                metadata={
                    "ad_id": int(idx),
                    "esco_id": int(row["esco_id"]),
                    "esco_label": row["esco_label"],
                    "chunk_index": i,
                },
            ))
    return docs


def build_skill_docs(df: pd.DataFrame) -> list[Document]:
    # Count each skill once per ad
    counts = Counter(skill for skills in df["skills"] for skill in set(skills))
    return [
        Document(page_content=skill, metadata={"skill": skill, "ad_count": n})
        for skill, n in counts.most_common()
    ]


def build_occupation_docs(df: pd.DataFrame) -> list[Document]:
    docs = []
    for label, group in df.groupby("esco_label"):
        counts = Counter(skill for skills in group["skills"] for skill in set(skills))
        skill_list = ", ".join(skill for skill, _ in counts.most_common())
        docs.append(Document(
            page_content=f"Occupation: {label}. Skills (by frequency): {skill_list}",
            metadata={
                "esco_id": int(group["esco_id"].iloc[0]),
                "esco_label": label,
                "ad_count": len(group),
            },
        ))
    return docs


def store(name: str, docs: list[Document], embeddings: OpenAIEmbeddings) -> int:
    """Recreate the collection so re-runs create no duplicates."""
    db = Chroma(
        collection_name=name,
        embedding_function=embeddings,
        persist_directory=str(config.CHROMA_DIR),
    )
    db.delete_collection()
    db = Chroma(
        collection_name=name,
        embedding_function=embeddings,
        persist_directory=str(config.CHROMA_DIR),
    )
    print(f"Embedding {len(docs)} docs into '{name}'...")
    db.add_documents(docs)
    return db._collection.count()


def main() -> None:
    if not config.OPENROUTER_API_KEY:
        sys.exit("Error: OPENROUTER_API_KEY is missing. Add it to .env (see .env.example).")

    df = load_data()
    report_short_ads(df)

    collections = {
        config.COLLECTION_JOBS: build_job_docs(df),
        config.COLLECTION_SKILLS: build_skill_docs(df),
        config.COLLECTION_OCCUPATIONS: build_occupation_docs(df),
    }

    embeddings = OpenAIEmbeddings(
        model=config.EMBEDDING_MODEL,
        base_url=config.OPENROUTER_BASE_URL,
        api_key=config.OPENROUTER_API_KEY,
        check_embedding_ctx_length=False,
    )

    config.CHROMA_DIR.mkdir(parents=True, exist_ok=True)
    counts = {}
    try:
        for name, docs in collections.items():
            counts[name] = store(name, docs, embeddings)
    except openai.APIError as e:
        # API problems: wrong key, rate limit, network, OpenRouter down
        sys.exit(f"Error: embedding API call failed ({type(e).__name__}): {e}")
    except ValueError as e:
        # Chroma rejects invalid data, e.g. wrong metadata types
        sys.exit(f"Error: storing in Chroma failed: {e}")


if __name__ == "__main__":
    main()
