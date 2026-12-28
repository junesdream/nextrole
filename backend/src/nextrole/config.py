"""Central settings for NextRole (paths, models, languages)."""

import os
from pathlib import Path

from dotenv import load_dotenv

# Read variables from .env into os.environ (e.g. OPENROUTER_API_KEY)
load_dotenv()

# --- Paths ---
# config.py -> nextrole -> src -> backend/ (data/ and logs/ live here)
PROJECT_ROOT = Path(__file__).resolve().parents[2]
# backend/ -> repo root; docs/ is shared by backend and frontend
REPO_ROOT = PROJECT_ROOT.parent
DOCS_DIR = REPO_ROOT / "docs"
DATA_PROCESSED = PROJECT_ROOT / "data" / "processed"
JOBSET_CSV = DATA_PROCESSED / "jobset_it.csv"

# --- Data prep ---
MIN_AD_LENGTH = 200  # ads shorter than this (chars) are dropped

# --- OpenRouter (OpenAI-compatible API) ---
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

# --- Models ---
# Embeddings stay the same for every LLM: the vector DB was built with this model
EMBEDDING_MODEL = "openai/text-embedding-3-small"  # decision 21.10.
# Texts per embedding API request (OpenRouter max 300,000 tokens per request;
# 200 full ads of max ~1,000 tokens each stay below it)
EMBEDDING_BATCH_SIZE = 200
LLM_MODEL = "openai/gpt-5-mini"  # default

# Models the user can choose in the sidebar (label -> OpenRouter id)
AVAILABLE_MODELS = {
    "OpenAI GPT-5 mini": "openai/gpt-5-mini",
    "Anthropic Claude Haiku 5.5": "anthropic/claude-haiku-5.5",
    "Google Gemini 3.8 Flash": "google/gemini-3.8-flash",
}
# Send the OpenRouter reasoning parameter (effort "low") only to these models
REASONING_LOW_MODELS = {"openai/gpt-5-mini"}
# Judge of the RAG evaluation (evaluation/rag_eval.py): scores the answers of LLM_MODEL, so it must be
# another model, with a price in PRICES_PER_1M
EVAL_JUDGE_MODEL = os.getenv("NEXTROLE_JUDGE_MODEL") or "anthropic/claude-haiku-5.5"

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
COLLECTION_JOBS_FULL = "job_postings_full"  # 1 ad = 1 document (A/B test vs. chunks)
# Job ads for agent and analysis: full ads (A). The evaluation shows no clear winner; A is kept for
# its higher context recall than chunks, see docs/rag-evaluation.md ("Decision").
# The knowledge base page keeps chunks (B) as default.
COLLECTION_JOBS_AGENT = COLLECTION_JOBS_FULL
# Hybrid = BM25 + vector search merged with RRF (rag/hybrid.py); score is then RRF (bigger = better)
USE_HYBRID_FOR_KNOWLEDGE = True   # chat tool search_knowledge + knowledge base page (keyword queries)
USE_HYBRID_FOR_ANALYSIS = False   # analysis, plan, occupation vote; slightly lower recall (docs/rag-evaluation.md)
# Label for job ad scores in plan page and PDF export (analysis results)
SCORE_LABEL = "RRF score" if USE_HYBRID_FOR_ANALYSIS else "distance"
COLLECTION_LIVE = "live_postings"  # live ads from Arbeitnow (pipeline/live_update.py), separate from JobSet
COLLECTION_SKILLS = "skills"
COLLECTION_OCCUPATIONS = "occupations"

# --- Chunking (job_postings only) ---
CHUNK_SIZE = 1000
CHUNK_OVERLAP = 200

# --- Tools ---
REQUIRED_SKILL_SHARE = 0.3  # skill in >= 30% of an occupation's ads -> required
MAX_CV_CHARS = 20000  # longer CVs are rejected (cost + prompt size)
MAX_AD_CHARS = 10000  # compare_with_job_ad: longer job ads are rejected (cost + prompt size)
JOB_AD_MIN_CHARS = 1500  # chat messages longer than this count as a pasted job ad (job-ad tools only)
MAX_MESSAGE_CHARS = 2000  # longer chat messages / search questions are rejected
ESCO_MATCH_MAX_DISTANCE = 0.8  # CV skill -> ESCO skill only if Chroma distance <= this

# --- Semantic skill matching (tools/skill_match.py) ---
# A user skill counts for a required skill with another name if the cosine similarity of their
# embeddings is at least this. Measured on 40 pairs: precision 0.75, recall 0.45 (3 false matches,
# 11 missed), see docs/skill-match-evaluation.md (evaluation/skill_match_eval.py)
SKILL_MATCH_MIN_SIMILARITY = 0.70
EMBEDDING_CACHE_DB = PROJECT_ROOT / "data" / "embedding_cache.db"  # *.db is in .gitignore

# --- Evidence per missing skill (tools/skill_evidence.py) ---
EVIDENCE_ADS_PER_SKILL = 3
EVIDENCE_SEARCH_K = 12  # hits per search (vector, BM25) before ranking
EVIDENCE_CANDIDATES = 4  # ads per skill that the LLM checks if no ad names the skill
EVIDENCE_QUOTE_CHARS = 200

# --- Live job ads (Arbeitnow, free public API, no key) ---
ARBEITNOW_URL = "https://www.arbeitnow.com/api/job-board-api"  # 300 ads per page, newest first
LIVE_MAX_PAGES = 2
LIVE_TIMEOUT_S = 20  # per HTTP request; failed requests are retried once
# A job is IT if its title or a tag contains one of these (case-insensitive substring,
# so "Softwareentwickler" matches "software"); all-caps keywords like "IT" match as a whole word only
LIVE_IT_KEYWORDS = [
    "developer", "engineer", "software", "data", "devops", "frontend", "backend",
    "fullstack", "IT", "cloud", "security", "admin",
]
LIVE_VOTE_K = 20  # closest JobSet ads (job_postings_full) for the esco_label majority vote
LIVE_EMBED_CHARS = 8000  # ad text cut before embedding (stays below the embedding token limit)
LIVE_MAX_DISTANCE = 1.0  # search_job_postings: live hits with a larger vector distance are dropped (start value)

# --- Scheduler (pipeline/scheduler.py) ---
SCHEDULE_FILE = PROJECT_ROOT / "data" / "schedule.json"  # written by the UI
SCHEDULE_HISTORY_FILE = PROJECT_ROOT / "data" / "schedule_history.json"  # written by runs + worker heartbeat
SCHEDULE_INTERVALS = {15: "15 min", 60: "1 h", 1440: "1 day"}  # minutes -> label
SCHEDULER_TICK_S = 30  # how often the worker checks if a run is due
WORKER_ALIVE_S = 120  # heartbeat younger than this -> worker counts as running
SCHEDULE_HISTORY_MAX = 200  # runs kept in the history file
DIGEST_K = 10  # max live ads per digest
DIGEST_MAX_DISTANCE = 1.25  # vector distance (L2) cut-off for "matches the target role";
# measured 2026-10-23: role matches <= 1.25, unrelated roles ("Nurse", "Pastry chef") >= 1.33

# --- Context7 (public remote MCP server, learning resources per plan step) ---
CONTEXT7_MCP_URL = "https://mcp.context7.com/mcp"
CONTEXT7_API_KEY = os.getenv("CONTEXT7_API_KEY")  # optional, higher rate limits; sent as header
CONTEXT7_SNIPPET_CHARS = 400  # plain-text doc excerpt shown in the plan
CONTEXT7_MAX_CANDIDATES = 3  # libraries the user can choose from

# --- GitHub issues from plan steps (integrations/github_issues.py) ---
# Fine-grained token with "Issues: read and write" on GITHUB_REPO; only sent as a header, never logged.
# Both unset -> the "Create GitHub issue" buttons are disabled, the rest of the app works.
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
GITHUB_REPO = os.getenv("GITHUB_REPO")  # "owner/name"
GITHUB_API_URL = "https://api.github.com"
GITHUB_TIMEOUT_S = 10  # per HTTP request (the whole create is limited by TOOL_TIMEOUT_S)

# --- Monitoring ---
# USD per 1M tokens; check current prices on openrouter.ai/models
PRICES_PER_1M = {
    "openai/gpt-5-mini": {"input": 0.25, "output": 2.00},
    "anthropic/claude-haiku-5.5": {"input": 0.10, "output": 0.50},
    "google/gemini-3.8-flash": {"input": 0.75, "output": 3.75},  # 50% promo price on 2026-10-22
    "openai/text-embedding-3-small": {"input": 0.02, "output": 0.0},
}
LOG_DIR = PROJECT_ROOT / "logs"
EVENTS_FILE = LOG_DIR / "events.jsonl"  # structured events for the Analytics page (no CV text or chat content)

# --- Accounts & memory (users.py) ---
USERS_DB = PROJECT_ROOT / "data" / "users.db"  # SQLite, created on first use (*.db is in .gitignore)
USERNAME_MIN, USERNAME_MAX = 3, 30
PASSWORD_MIN = 8  # bcrypt uses at most 72 bytes; longer passwords are rejected
ANSWER_LENGTHS = ("short", "detailed")
MAX_MEMORY_CHARS = 300  # language, answer_length, target_role
MAX_NOTE_CHARS = 1000   # all notes together (one "note" item, new notes are appended)

# --- API login sessions (sessions.py, api/auth.py) ---
SESSION_DAYS = 7  # a session expires this long after login
SESSION_COOKIE = "nextrole_session"
COOKIE_SECURE = os.getenv("NEXTROLE_COOKIE_SECURE") == "1"  # set to 1 behind HTTPS; off for localhost
# Set to 1 to stop new accounts; login keeps working. Default: open
REGISTRATION_CLOSED = os.getenv("NEXTROLE_REGISTRATION_CLOSED") == "1"

# --- Resilience (resilience.py) ---
DEV_MODE = os.getenv("NEXTROLE_DEV") == "1"  # shows the failure simulator under AI settings
TOOL_TIMEOUT_S = 30  # a tool or analysis step without a result after this counts as failed
FALLBACK_MODEL = "anthropic/claude-haiku-5.5"  # used when the chosen model fails twice
LLM_RETRY_BACKOFF_S = 2.0  # wait before the one retry of a failed LLM call

# --- Limits ---
RATE_LIMIT_PER_MINUTE = 5  # user requests (chat turn, analysis, search) per 60 s
SESSION_BUDGET_USD = 0.50  # limits.check_budget, not used by the API
USER_DAILY_BUDGET_USD = 0.50  # API: per user and UTC day (user_limits.py)
