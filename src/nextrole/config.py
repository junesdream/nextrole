"""Central settings for NextRole (paths, models, languages)."""

import os
from pathlib import Path

from dotenv import load_dotenv

# Read variables from .env into os.environ (e.g. OPENROUTER_API_KEY)
load_dotenv()

# --- Paths ---
# config.py -> nextrole -> src -> project root
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_PROCESSED = PROJECT_ROOT / "data" / "processed"
JOBSET_CSV = DATA_PROCESSED / "jobset_it.csv"

# --- Data prep ---
MIN_AD_LENGTH = 200  # ads shorter than this (chars) are dropped

# --- OpenRouter (OpenAI-compatible API) ---
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

# --- Models ---
EMBEDDING_MODEL = "openai/text-embedding-3-small"  # decision 21.10.
LLM_MODEL = "openai/gpt-5-mini"

# --- Languages (decision 21.10.: A+) ---
SUPPORTED_LANGUAGES = {
    "en": "English",
    "de": "Deutsch",
    "es": "Español",
    "it": "Italiano",
    "fr": "Français",
}

# --- Vector DB (Chroma) ---
CHROMA_DIR = PROJECT_ROOT / "data" / "chroma_db"
COLLECTION_JOBS = "job_postings"
COLLECTION_SKILLS = "skills"
COLLECTION_OCCUPATIONS = "occupations"

# --- Chunking (job_postings only) ---
CHUNK_SIZE = 1000
CHUNK_OVERLAP = 200

# --- Tools ---
REQUIRED_SKILL_SHARE = 0.3  # skill in >= 30% of an occupation's ads -> required
MAX_CV_CHARS = 20000  # longer CVs are rejected (cost + prompt size)
MAX_MESSAGE_CHARS = 2000  # longer chat messages / search questions are rejected
ESCO_MATCH_MAX_DISTANCE = 0.8  # CV skill -> ESCO skill only if Chroma distance <= this

# --- Monitoring ---
# USD per 1M tokens; check current prices on openrouter.ai/models
PRICES_PER_1M = {
    "openai/gpt-5-mini": {"input": 0.25, "output": 2.00},
    "openai/text-embedding-3-small": {"input": 0.02, "output": 0.0},
}
LOG_DIR = PROJECT_ROOT / "logs"
