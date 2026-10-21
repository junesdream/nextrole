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

# --- OpenRouter (OpenAI-compatible API) ---
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

# --- Models ---
EMBEDDING_MODEL = "openai/text-embedding-3-small"  # decision 21.10.

# --- Languages (decision 21.10.: A+) ---
SUPPORTED_LANGUAGES = {
    "en": "English",
    "de": "Deutsch",
    "es": "Español",
    "it": "Italiano",
    "fr": "Français",
}