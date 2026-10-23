# 🧭 NextRole

**Your RAG-powered career coach for moving into IT.**
NextRole is a career-transition assistant for career changers into IT: CV → skills → gap → learning plan with sources.

![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)
![Framework](https://img.shields.io/badge/Framework-Streamlit-FF4B4B?logo=streamlit&logoColor=white)
![LLM](https://img.shields.io/badge/LLM-OpenRouter-6566F1)
![RAG](https://img.shields.io/badge/RAG-LangChain%20%2B%20Chroma-1C3C3C?logo=langchain&logoColor=white)

> Turing College · AI Engineering · Sprint 2 project

---

## 🧠 Overview

You paste your CV (or upload a PDF), name your target IT role and ask questions in your own language.
NextRole extracts your skills, maps them to ESCO, finds the matching occupation in 1,248 IT job ads and shows what you already have and what is missing.
It then builds a prioritized learning plan in which every step points to real job ads as evidence.
The app serves the applicant only: it helps people orient themselves, it does not rank or screen candidates.

---

## ⚙️ Core Features

| Feature | Description |
|---|---|
| 🔎 **RAG with query translation** | One LLM call detects the language, translates the question to English and writes 3 search variants (multi-query); results are merged with the best distance per ad. |
| 🗂️ **Structured retrieval** | Chroma metadata filters (`esco_label`) limit the search to one occupation; every chunk keeps its `ad_id`. |
| 🧰 **6 tools with tool calling** | LangChain v1 agent picks the tools itself: `extract_skills`, `map_to_esco`, `get_occupation_requirements`, `compute_skill_gap`, `search_job_postings`, `search_knowledge`. |
| 🏷️ **ESCO skill mapping** | CV skills are mapped to ESCO skill names (one batch embedding call, distance threshold 0.8). |
| 📊 **Skill gap + coverage check** | An LLM marks required skills already covered by your skills (e.g. "SQL" covers "use query languages") before a deterministic gap calculation. |
| 🗺️ **Learning plan with sources** | Prioritized steps with why, action, duration in weeks and the `ad_id`s that support each step. |
| 🌍 **Multi-language** | Ask in English, Deutsch, Español, Italiano or Français; the knowledge base stays English, answers come in your chosen language. |
| 🛡️ **Security guard** | Empty, too long and typical prompt injection inputs are blocked before any LLM call. |
| 🔬 **RAG process visualization** | The knowledge base page shows question → detected language → English query → variants → hits. |
| 📈 **Occupation vote chart** | Bar chart of which occupations the role search matched (majority vote over 20 hits). |
| ⏱️ **Live progress** | Agent and analysis steps appear live in a status box, each finished analysis step with its duration. |

---

## 🛠️ Tech Stack

- 🐍 **Python 3.12+**
- 📦 **uv**: package and environment management (`src/` layout)
- 🎈 **Streamlit**: multi-page UI (`st.navigation`)
- 🦜 **LangChain v1**: `create_agent`, tools, structured output
- 🔌 **langchain-openai → OpenRouter**: `openai/gpt-5-mini` (LLM) and `openai/text-embedding-3-small` (embeddings)
- 🧮 **Chroma** (`langchain-chroma`): local vector store with metadata filters
- 🐼 **pandas**: data prep and skill statistics
- 🧱 **Pydantic**: structured results for every tool
- 🧪 **pytest**: unit tests
- 🧹 **Ruff**: linting

---

## 🏗️ Architecture

```
┌──────────────────────────────────────────────────────────────┐
│ [Streamlit UI]  app.py + ui/                                 │
│   Profile · Chat · Skill gap & plan · Knowledge base         │
└──────────────────────────────┬───────────────────────────────┘
                               ▼
┌──────────────────────────────────────────────────────────────┐
│ [Guard]  guard.py: empty · max 2,000 chars · injection regex │
└──────────────────────────────┬───────────────────────────────┘
                               ▼
┌──────────────────────────────────────────────────────────────┐
│ [Agent / Analysis]                                           │
│   agent.py     LLM chooses tools (chat)                      │
│   analysis.py  fixed pipeline + learning plan (plan page)    │
└──────────────────────────────┬───────────────────────────────┘
                               ▼
┌──────────────────────────────────────────────────────────────┐
│ [Tools]  tools/                                              │
│   extract_skills · map_to_esco · get_occupation_requirements │
│   check_skill_coverage · compute_skill_gap                   │
│   search_job_postings · create_learning_plan                 │
└──────────────────────────────┬───────────────────────────────┘
                               ▼
┌──────────────────────────────────────────────────────────────┐
│ [Query translation + Retriever]  rag/                        │
│   detect language → English query → 3 variants → search     │
└──────────────────────────────┬───────────────────────────────┘
                               ▼
┌──────────────────────────────────────────────────────────────┐
│ [Chroma]  job_postings · skills · occupations                │
└──────────────────────────────────────────────────────────────┘
        LLM + embeddings: OpenRouter (OpenAI-compatible API)
```

**Ingestion pipeline** (one-time):

```
[JobSet on Hugging Face]
        │  pipeline/data_prep.py   IT subset (17 ISCO codes), drop ads < 200 chars
        ▼
[data/processed/jobset_it.csv]  1,248 ads
        │  pipeline/ingest.py      chunk 1000/200 · embed · store
        ▼
[Chroma]  job_postings · skills · occupations
```

| File | Responsibility |
|---|---|
| `app.py` | Streamlit entry point: page config, language selector, navigation |
| `ui/` | Pages: `profile.py` (CV + target role), `chat.py` (agent chat), `plan.py` (skill gap & learning plan), `knowledge.py` (KB info + search) |
| `agent.py` | LangChain v1 agent with 6 tools; `run_chat` (CLI) and `run_chat_stream` (live UI events) |
| `analysis.py` | Fixed analysis pipeline with step timing; shared coverage-before-gap helper |
| `tools/` | Domain tools: CV skills, ESCO mapping, occupation requirements, skill coverage, skill gap, job search, learning plan |
| `rag/` | `retriever.py` (Chroma search) and `query_translation.py` (language detection, translation, multi-query) |
| `pipeline/` | `data_prep.py` (IT subset CSV) and `ingest.py` (build the Chroma collections) |
| `guard.py` | Input guard: empty, length and prompt injection checks |
| `prompts.py` | All system prompts (skill extraction, query translation, career coach, coverage, learning plan) |
| `config.py` | Paths, models, languages, thresholds and limits |
| `evaluation/` | `language_check.py` and `security_check.py`: repeatable tests that write reports to `docs/` |
| `docs/` | Decision log and test reports |

---

## 🚀 Getting Started

### 1. Install dependencies

```bash
uv sync
```

### 2. Add your API key

```bash
cp .env.example .env
```

Then set `OPENROUTER_API_KEY` in `.env`.

### 3. Build the knowledge base

Run both commands from the project root:

```bash
uv run python -m nextrole.pipeline.data_prep   # download JobSet, keep the IT subset
uv run python -m nextrole.pipeline.ingest      # embed and store in data/chroma_db/
```

### 4. Start the app

```bash
uv run streamlit run src/nextrole/app.py
```

### 5. Open in the browser

http://localhost:8501

### 6. Run tests and evaluations

```bash
uv run pytest                                          # unit tests, no API calls
uv run python -m nextrole.evaluation.language_check    # writes docs/language-tests.md
uv run python -m nextrole.evaluation.security_check    # writes docs/security-tests.md
```

---

## 📚 Knowledge Base

| Collection | Documents | Content |
|---|---|---|
| `job_postings` | 3,042 chunks | Job ad text, chunked; metadata `ad_id`, `esco_id`, `esco_label`, `chunk_index` |
| `skills` | 690 | One ESCO skill per document; metadata `skill`, `ad_count` |
| `occupations` | 17 | One document per occupation with its skills by frequency; metadata `esco_id`, `esco_label`, `ad_count` |
| `live_postings` | ~200 (grows) | Live IT job ads from [Arbeitnow](https://www.arbeitnow.com), 1 ad = 1 document, id = Arbeitnow `slug`; metadata `source="arbeitnow"`, `url`, `title`, `company`, `location`, `created_at`, `remote`, `esco_label` / `esco_id` (majority vote over the 20 closest JobSet ads, no LLM), `first_seen` |

- **Dataset:** [Crisp-Unimib/JobSet](https://huggingface.co/datasets/Crisp-Unimib/JobSet), synthetic English job ads with ESCO skills, CC BY 4.0
- **IT subset:** 17 ISCO-08 codes, ads shorter than 200 chars removed → **1,248 ads**
- **Chunking:** `RecursiveCharacterTextSplitter`, chunk size 1000, overlap 200 (job ads only)
- ⚠️ The data is synthetic: for learning and career orientation only, not for automated hiring decisions.
- **Live jobs from [Arbeitnow](https://www.arbeitnow.com)** (free public job board API, no key): JobSet stays the main
  knowledge base; live ads are stored separately in `live_postings` and searched only on request
  (`include_live=True` in `search_job_postings` / the chat tool `search_knowledge`; their own top k, listed after the
  JobSet hits, with source and URL).
  - **Update:** `uv run python -m nextrole.pipeline.live_update` or **Update now** on the *Live updates* page: up to 2 pages
    (600 ads), IT filter on title/tags, HTML stripped, upsert by slug (unchanged ads are not re-embedded).
  - **Schedule:** set interval (15 min / 1 h / 1 day) and target role on the *Live updates* page, then start the worker
    `uv run python -m nextrole.pipeline.scheduler`. Each run (and its digest of new ads matching the target role)
    is logged in `data/schedule_history.json`.
  - Real ads are mostly from Germany/EU and often in German or French; the occupation is a vote over the 17 IT
    occupations of JobSet, so non-IT ads that pass the keyword filter (e.g. tag "Engineering") still get an IT label.

---

## ✅ Requirements Coverage

| Core requirement | Where | Evidence |
|---|---|---|
| Knowledge base for the domain | `pipeline/`, `data/chroma_db/` | 3 collections from 1,248 IT job ads |
| Retrieval with embeddings, chunking, similarity search | `pipeline/ingest.py`, `rag/retriever.py` | Chunking 1000/200, `similarity_search_with_score` |
| Query translation + structured retrieval | `rag/query_translation.py`, `tools/job_search.py` | Translation + 3 variants; `esco_label` metadata filter; [language tests](docs/language-tests.md) 5/5 |
| At least 3 tool calls | `agent.py`, `tools/` | 6 agent tools; tool calls shown in the chat |
| Domain specialisation + prompts | `prompts.py` | Career coach, skill extraction, coverage and learning plan prompts |
| Security measures for the domain | `guard.py`, `prompts.py`, `ui/profile.py` | [Security tests](docs/security-tests.md) 7/7, privacy note |
| LangChain + OpenRouter | `tools/cv_skills.py` (`get_llm`), `rag/retriever.py` | `ChatOpenAI` / `OpenAIEmbeddings` with OpenRouter base URL |
| Error handling | all tools, `agent.py`, UI pages | `openai.APIError` → `RuntimeError`; `ValueError` for bad input; `st.error` in the UI |
| Input validation | `guard.py`, `ui/profile.py` | Chat/search guard, CV and role checks; unit tests in `tests/` |
| Intuitive UI | `app.py`, `ui/` | 4 pages with sidebar language selector |
| Context and sources | `ui/chat.py`, `ui/plan.py` | "Sources" expanders with `ad_id`, label, distance, snippet |
| Tool call results | `ui/chat.py` | "Tool calls" expander with name, args and result |
| Progress indicators | `ui/chat.py`, `ui/plan.py`, `ui/knowledge.py` | Live `st.status` steps with durations, `st.spinner` |

| Optional task | Level | Where |
|---|---|---|
| E2 · Visualisation of RAG process | Easy | Knowledge base page: 5 numbered RAG steps |
| E3 · Source citations in responses | Easy | Chat cites `ad_id`s; learning plan steps list evidence ads |
| M3 · Protect against prompt injection | Medium | `guard.py` + system prompt rules + security tests |
| M6 · Visualisation of tool call results | Medium | Skill gap metrics, occupation vote chart, skill tables, plan cards |
| H4 · Multi-language support | Hard | EN/DE/ES/IT/FR via query translation; answers in the chosen language |

---

## 👤 Accounts & memory

- **Guest mode** works without an account; nothing is saved.
- **Register / log in** in the sidebar (username 3-30 characters, password at least 8). Passwords are stored only as
  bcrypt hashes in `data/users.db` (SQLite, created on first use). A failed login always shows the same message,
  whether the user exists or not; login attempts are limited per session.
- **Memory across sessions** (per user, applied after login): `language`, `answer_length` (short | detailed),
  `target_role` and `note`. They go into the coach's system prompt as a "User preferences" block, marked as user data,
  not instructions.
- **How things get saved:** the coach saves only when you explicitly ask it to (e.g. *"Remember that I prefer detailed
  answers"*, tool `remember_preference`, shown in the tool calls); the profile page can remember your target role, and
  your CV **only with the opt-in "Remember my CV"**.
- **My memory** page (logged in): see, edit and delete each item, or **Delete all my data** (incl. the saved CV).
- Rate limit and budget stay per browser session, also when logged in.

> **Privacy:** everything is stored locally in `data/users.db` (not in git, `*.db` is ignored), never sent anywhere
> except that preferences and the CV are part of the prompt sent to the LLM via OpenRouter when you use the chat or
> analysis. Passwords, hashes and memory values are never logged. This is a learning project: there is no e-mail
> verification or password reset, so do not reuse an important password.

---

## 🛡️ Security

| Layer | Type | Protects against |
|---|---|---|
| Input guard (`guard.py`) | Regex + length check before any LLM call | Empty input, messages over 2,000 chars, known injection phrases ("ignore previous instructions", "you are now", …) |
| System prompt rules | Prompt | Off-topic requests (career topics only) and injections that pass the guard |
| CV as data | Prompt + message roles | Instructions hidden in the CV (CV only in the user message; only length-checked so normal CVs are not blocked) |
| Structured output | Pydantic | Injected text changing the output format |
| No invented URLs | Prompt + post-filter | Invented URLs and course names; `ad_id`s and covered skills not in the input are removed |
| Privacy note | UI | CV stays in the browser session, not on disk; it is sent to the LLM (via OpenRouter) only for analysis |

Test report: [docs/security-tests.md](docs/security-tests.md)

---

## 🔍 Findings & Limitations

- **ESCO names differ from CV words:** "SQL" did not match "use query languages", so the gap listed SQL as missing → added an LLM coverage check before the gap calculation.
- **"AI Engineer" is not an ISCO occupation:** searching the occupations collection gave a wrong match → the occupation is chosen by majority vote over the top 20 job ad hits.
- **Chroma always returns a hit:** without a threshold, "FastAPI" became "Swift" → CV skills map to ESCO only if the distance is ≤ 0.8.
- **Speed:** a new analysis takes ~20–40 s, mostly two LLM calls (coverage check and learning plan); the same profile again is instant within the session.
- **Synthetic data:** JobSet ads are generated, so skill shares are indicative, not real market statistics.
- **Regex guard:** it only catches known patterns; new phrasings rely on the system prompt layer.

---

## 🔭 Next Steps

- E1 / M7 · Conversation history export (PDF, CSV, JSON)
- E4 · Interactive help / chatbot guide
- M5 · Token usage and cost display
- M10 · Logging and monitoring
- H1 · Hybrid search (keyword + vector)
- H7 · RAG evaluation (e.g. RAGAs)
- v2 · FastAPI backend + Next.js frontend (the AI logic is already separate from the UI)

---

## 📚 Docs

| File | Content |
|---|---|
| [docs/decisions.md](docs/decisions.md) | Decision log: what, why, alternative and lesson for each step |
| [docs/language-tests.md](docs/language-tests.md) | Multi-language test: same question in 5 languages (5/5 passed) |
| [docs/security-tests.md](docs/security-tests.md) | Guard and CV injection tests (7/7 passed) |

---

## 👤 Author

**Jun** ([@junesdream](https://github.com/junesdream))
AI Engineering • Software & Full-Stack Development • Electronic Music
