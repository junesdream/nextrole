"""Embeddings of short texts (skill names), cached in SQLite so each text is paid for once.

Only a hash of model and text is stored, never the text. A broken cache is not an error: the
texts are embedded again.
"""
import hashlib
import sqlite3
from contextlib import closing
from time import perf_counter

import numpy as np

from nextrole import config
from nextrole.monitoring import logger
from nextrole.rag import retriever
from nextrole.runtime import current_usage_tracker

_READ_CHUNK = 500  # keys per SELECT (SQLite limits the number of parameters)


def _key(text: str) -> str:
    return hashlib.sha256(f"{config.EMBEDDING_MODEL}\n{text}".encode()).hexdigest()


def _connect() -> sqlite3.Connection:
    config.EMBEDDING_CACHE_DB.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.EMBEDDING_CACHE_DB, timeout=5)
    conn.execute("CREATE TABLE IF NOT EXISTS embeddings (key TEXT PRIMARY KEY, vector BLOB NOT NULL)")
    return conn


def _read(keys: list[str]) -> dict[str, np.ndarray]:
    found = {}
    try:
        with closing(_connect()) as conn:
            for start in range(0, len(keys), _READ_CHUNK):
                chunk = keys[start:start + _READ_CHUNK]
                marks = ",".join("?" * len(chunk))
                for key, blob in conn.execute(f"SELECT key, vector FROM embeddings WHERE key IN ({marks})", chunk):
                    found[key] = np.frombuffer(blob, dtype=np.float32)
    except (sqlite3.Error, OSError) as e:
        logger.warning("cannot read the embedding cache: %s", type(e).__name__, extra={"step": "match_skills"})
    return found


def _write(vectors: dict[str, np.ndarray]) -> None:
    try:
        with closing(_connect()) as conn, conn:
            conn.executemany(
                "INSERT OR REPLACE INTO embeddings (key, vector) VALUES (?, ?)",
                [(key, vector.tobytes()) for key, vector in vectors.items()],
            )
    except (sqlite3.Error, OSError) as e:
        logger.warning("cannot write the embedding cache: %s", type(e).__name__, extra={"step": "match_skills"})


def _request_embeddings(texts: list[str]) -> list[list[float]]:
    """One batched API call with the key of this request; its cost counts towards the user's budget."""
    start = perf_counter()
    vectors = retriever.get_embeddings().embed_documents(texts)
    if tracker := current_usage_tracker():
        tracker.add_embedding_usage(texts, perf_counter() - start)
    return vectors


def embed(texts: list[str]) -> np.ndarray:
    """One row per text (texts must not be empty). Only texts that are not cached are sent to the API,
    all of them in one call. Raises openai.APIError like embed_documents."""
    keys = {text: _key(text) for text in texts}
    known = _read(list(keys.values()))
    missing = [text for text, key in keys.items() if key not in known]
    if missing:
        new = {
            keys[text]: np.asarray(vector, dtype=np.float32)
            for text, vector in zip(missing, _request_embeddings(missing), strict=True)
        }
        _write(new)
        known |= new
    return np.stack([known[keys[text]] for text in texts])
