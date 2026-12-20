# 🧭 NextRole

**Your RAG-powered career coach for moving into IT.**
NextRole is a career-transition assistant for career changers into IT: CV → skills → gap → learning plan with sources.

![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)
![Framework](https://img.shields.io/badge/Framework-Streamlit-FF4B4B?logo=streamlit&logoColor=white)
![LLM](https://img.shields.io/badge/LLM-OpenRouter-6566F1)
![RAG](https://img.shields.io/badge/RAG-LangChain%20%2B%20Chroma-1C3C3C?logo=langchain&logoColor=white)
![MCP](https://img.shields.io/badge/MCP-server%20%2B%20client-555555)

> Turing College · AI Engineering · Sprint 2 project

---

## 🧠 Overview

You paste your CV (or upload a PDF), name your target IT role and ask questions in your own language.
NextRole extracts your skills, maps them to ESCO, finds the matching occupation in 1,248 IT job ads and shows what you already have and what is missing.
It then builds a structured, prioritized learning plan in which every step points to real job ads as evidence, and you can turn plan steps into GitHub issues after a preview.
The app serves the applicant only: it helps people orient themselves, it does not rank or screen candidates.

---

## 🚀 Quick tour

NextRole turns a CV and a target role into a skill gap and a learning plan backed by real IT job ads.
It is built for career changers who want to move into IT and need to know what to learn first.
What makes it special: every step shows its evidence or says "no supporting ad", tool results are clickable, and nothing is written to an external system (GitHub) without your approval; CV and questions are sent to the LLM via OpenRouter.

**2-minute demo path:**
1. Sign in via the sidebar (*Log in / Register*); your saved profile loads, otherwise fill in **Profile** first.
2. Open **Skill gap & plan** and click **Analyze my profile**.
3. Select rows in the "Missing" table → **Update plan for selected skills**, or click a bar in the votes chart to compare occupations.
4. On a plan step, click **Create GitHub issue**, edit the preview, then **Confirm & create**.
5. Ask the **Chat** *"Show me job ads that fit my profile."* and open the expanders under the answer: **Tool calls** appears when the agent used a tool, **Sources** when it searched job ads or the knowledge base.

---

## ⚙️ Core Features

**RAG and analysis**

| Feature | Description |
|---|---|
| 🔎 **RAG with query translation** | One LLM call detects the language, translates the question to English and writes 3 search variants (multi-query); results are merged, best hit per ad. |
| 🗂️ **Structured retrieval** | Chroma metadata filters (`esco_label`) limit the search to one occupation; every JobSet document keeps its `ad_id`; live ads are identified by slug and URL. |
| 🧪 **RAG evaluation + A/B + hybrid search** | `rag_eval.py`: hit rate + 4 RAGAs metrics for A = full ads, B = chunks 1000/200, C = hybrid (BM25 + vector, Reciprocal Rank Fusion). Agent and analysis use A; chat `search_knowledge` and the knowledge base page use hybrid ([report](docs/rag-evaluation.md)). |
| 🏷️ **ESCO skill mapping** | CV skills are mapped to ESCO skill names (one batch embedding call, distance threshold 0.8). |
| 📊 **Skill gap + coverage check** | An LLM marks required skills already covered by your skills (e.g. "SQL" covers "use query languages") before a deterministic gap calculation. |
| 🗺️ **Structured learning plan** | Max. 6 steps, each with skill, why, one-sentence action, **deliverables** (checklist), duration in weeks and the supporting `ad_id`s. An **overview table** (Skill · Weeks · Evidence) comes first; a **coverage caption** names missing skills that got no step. |
| 🎯 **Focused plan** (Oleg 5A) | Select rows in the "Missing" table → **Update plan for selected skills**; **Reset to full plan** goes back. A Python filter keeps only steps for the selected skills; same selection = cached, no second LLM call. |
| 📈 **Click-to-compare chart** (Oleg 5B) | Click a bar in the occupation votes chart to see your gap against that occupation (no LLM call); **Back to matched occupation** restores it. The plan only changes when you click "Update plan". |
| 🌍 **Multi-language** | English, Deutsch, Español, Italiano, Français; the knowledge base stays English, answers come in your chosen language. |

**Agent and integrations**

| Feature | Description |
|---|---|
| 🧰 **9 agent tools** | LangChain v1 `create_agent` picks the tools itself: `extract_skills`, `map_to_esco`, `get_occupation_requirements`, `compute_skill_gap`, `compare_with_job_ad`, `search_job_postings`, `search_knowledge`, `remember_preference`, `propose_github_issue`. Every call and result is shown in the chat. |
| 📄 **Compare your CV with a specific job ad** (chat) | Paste a job ad into the chat or attach it as PDF/TXT ("What do I still need to learn for this job?"). In that turn the agent only gets `extract_skills`, `map_to_esco` and `compare_with_job_ad`. The ad's skills are extracted freely (must-have vs. nice-to-have, translated to English), matched via ESCO internally and shown under their original ad names; a strict coverage check counts only direct synonyms, not related tools. |
| 🐙 **GitHub issues with preview & approval** (Oleg 10) | **Plan page:** "Create GitHub issue" per step → editable preview (no API call) → **Confirm & create** → link. **Chat:** the agent's `propose_github_issue` only drafts; the preview form appears under the answer and only your click creates the issue. The agent has no create tool. Idempotency key (user + target role + skill) as a hidden marker → never a duplicate ("Already exists: #n"). |
| 📚 **Context7 learning resources** (remote MCP) | Per plan step: **Find learning resources (Context7)** → LLM maps the skill to a library (or "none") → up to 3 candidates → you pick one, edit the link text → **Add to plan** (also in the exports). |
| 🔌 **Own MCP server** | `mcp_server.py` (stdio) exposes `search_job_postings`, `get_occupation_requirements`, `map_to_esco`, `compute_skill_gap` to any MCP client, e.g. Claude Code ([docs/mcp.md](docs/mcp.md)). |
| 📰 **Live updates** | Real IT ads from [Arbeitnow](https://www.arbeitnow.com) in a separate collection; **Update now** or a scheduled worker with run history and a digest of new ads for your target role. |

**App, safety and operations**

| Feature | Description |
|---|---|
| ❓ **Help page** | First page: how NextRole works, example questions (also as buttons in an empty chat). |
| 🤖 **Model choice** | GPT-5 mini (default), Claude Haiku 5.5 or Gemini 3.8 Flash via OpenRouter; optional own API key for the session (never logged or saved). |
| 💰 **Token usage and cost** | Tokens and cost under every answer and per session in the sidebar. |
| 🚦 **Rate limit and budget** | 5 requests per minute and a USD 0.50 budget per browser session. |
| 📤 **Exports** | Chat as JSON / Markdown; learning plan as PDF / CSV / JSON (incl. deliverables and Context7 resources). |
| 👤 **Accounts and memory** | Optional register / log in; per-user preferences (language, answer length, target role, notes), opt-in saved CV, "My memory" page. Guest mode saves nothing. |
| 📉 **Analytics dashboard** | Structured events (metadata only) → KPIs, cost per day, latency per step, tool usage, languages, occupations, guard and rate-limit blocks, failures, live updates and RAG quality. |
| 🩹 **Recovery from failure** (Oleg 11) | Every tool: 30 s timeout, structured error result. Every LLM call: 1 retry, then fallback model. Chat: "Incomplete: <tool> failed" + **Retry**. Plan page: finished steps are kept, **Retry failed steps** resumes. Dev-only failure simulator. |
| 🛡️ **Security guard** | Empty, too long and typical prompt injection inputs are blocked before any LLM call. |
| 🔬 **RAG process visualization** | The knowledge base page shows question → detected language → English query → variants → hits, with an A/B and a hybrid checkbox. |
| ⏱️ **Live progress** | Agent and analysis steps appear live in a status box, each finished analysis step with its duration. |

---

## 🛠️ Tech Stack

- 🐍 **Python 3.12+**
- 📦 **uv**: package and environment management (`backend/` with `src/` layout)
- ⚡ **FastAPI**: API backend in `backend/src/nextrole/api/` (first endpoint: `GET /health`); it will replace the Streamlit pages step by step, with a Next.js frontend in `frontend/` (not created yet)
- 🎈 **Streamlit**: multi-page UI (`st.navigation`), Altair charts with click selection
- 🦜 **LangChain v1**: `create_agent`, tools, middleware, structured output
- 🔌 **langchain-openai → OpenRouter**: `openai/gpt-5-mini` (default LLM), `anthropic/claude-haiku-5.5` (choice + fallback), `google/gemini-3.8-flash`; `openai/text-embedding-3-small` (embeddings)
- 🧮 **Chroma** (`langchain-chroma`): local vector store with metadata filters
- 🔤 **rank-bm25**: keyword side of the hybrid search
- 📏 **RAGAs**: RAG evaluation
- 🧩 **mcp** (official SDK): own MCP server (stdio) and Context7 client (streamable HTTP)
- 🌐 **httpx**: Arbeitnow and GitHub REST API
- 🔐 **SQLite + bcrypt**: accounts and memory
- 📄 **fpdf2 / pypdf**: PDF export and CV upload
- 🐼 **pandas**: data prep, statistics, analytics
- 🧱 **Pydantic**: structured results for every tool
- 🧪 **pytest** (incl. Streamlit `AppTest`): 367 unit and UI tests
- 🧹 **Ruff**: linting

---

## 🏗️ Architecture

```mermaid
flowchart TD
    subgraph UI["Streamlit UI · app.py + ui/"]
        help["Help"]
        profile["Profile"]
        chat["Chat"]
        plan["Skill gap & plan"]
        kb["Knowledge base"]
        live["Live updates"]
        memory["My memory (logged in)"]
        analyticsPage["Analytics"]
    end

    guard["guard.py<br/>input guard"]
    limits["limits.py<br/>rate limit · budget"]
    profileCheck["ui/profile.py<br/>CV + target role validation"]
    users[("users.py<br/>SQLite: accounts + memory")]

    subgraph AGENT["agent.py · LangChain v1 agent"]
        agentTools["extract_skills · map_to_esco · get_occupation_requirements<br/>compute_skill_gap · search_job_postings · search_knowledge<br/>remember_preference · propose_github_issue (draft only)"]
    end

    analysisPipe["analysis.py<br/>fixed pipeline: 6 steps incl. check_skill_coverage<br/>+ tools/learning_plan.py"]

    subgraph RES["resilience.py"]
        callTool["call_tool: timeout + structured error"]
        fallback["call_with_fallback: retry + fallback model"]
    end

    subgraph RAG["rag/"]
        qt["query_translation.py<br/>language · English query · 3 variants"]
        retr["retriever.py (vector)"]
        hyb["hybrid.py (BM25 + RRF)"]
    end

    chroma[("Chroma<br/>job_postings · job_postings_full<br/>skills · occupations · live_postings")]
    llm["OpenRouter<br/>LLMs + embeddings"]

    subgraph INT["integrations/"]
        c7["context7.py"]
        gh["github_issues.py"]
    end
    c7ext["Context7 MCP server (remote)"]
    ghext["GitHub REST API"]

    mcpServer["mcp_server.py (stdio)"]
    mcpClient["MCP client, e.g. Claude Code"]

    subgraph PIPE["pipeline/"]
        ingest["data_prep.py + ingest.py"]
        liveUpd["live_update.py + scheduler.py"]
    end
    arbeitnow["Arbeitnow API"]

    monitoring["monitoring.py<br/>backend/logs/nextrole.log · backend/logs/events.jsonl"]

    chat --> guard
    kb --> guard
    live --> guard
    chat --> limits
    plan --> limits
    kb --> limits
    live --> limits
    chat --> AGENT
    plan --> analysisPipe
    kb --> qt
    profile --> profileCheck
    profile --> users
    memory --> users
    agentTools --> users
    AGENT --> RES
    analysisPipe --> RES
    RES --> llm
    agentTools --> RAG
    analysisPipe --> RAG
    qt --> retr
    qt --> hyb
    retr --> chroma
    hyb --> chroma
    plan --> c7 --> c7ext
    plan -- "Confirm & create" --> gh
    chat -- "Confirm & create" --> gh
    gh --> ghext
    mcpClient --> mcpServer --> RAG
    live --> liveUpd
    liveUpd --> arbeitnow
    liveUpd --> chroma
    ingest --> chroma
    RES --> monitoring
    AGENT --> monitoring
    monitoring --> analyticsPage
```

**Ingestion pipeline** (one-time):

```
[JobSet on Hugging Face]
        │  pipeline/data_prep.py   IT subset (17 ISCO codes), drop ads < 200 chars
        ▼
[backend/data/processed/jobset_it.csv]  1,248 ads
        │  pipeline/ingest.py               chunk 1000/200 · embed · store (job_postings, skills, occupations)
        │  pipeline/ingest.py --only-full   1 ad = 1 document (job_postings_full)
        ▼
[Chroma]  backend/data/chroma_db/
```

| File | Responsibility |
|---|---|
| `app.py` | Streamlit entry point: sidebar (log in / register, language, model, API key, usage, dev failure simulator), navigation |
| `ui/` | Pages: `help.py`, `profile.py` (CV + target role), `chat.py` (agent chat + issue previews), `plan.py` (skill gap, chart, learning plan, Context7, GitHub issues), `knowledge.py` (KB info + search), `updates.py` (live updates + schedule), `memory.py` (My memory), `analytics.py` |
| `agent.py` | LangChain v1 agent with 9 tools (3 in job ad turns); `run_chat` (CLI) and `run_chat_stream` (live UI events) |
| `analysis.py` | Fixed analysis pipeline with step timing, partial results and resume; occupation comparison for the chart |
| `tools/` | Domain tools: CV skills, ESCO mapping, occupation requirements, skill coverage, skill gap, job search, learning plan |
| `rag/` | `retriever.py` (Chroma), `query_translation.py` (language detection, translation, multi-query), `hybrid.py` (BM25 + RRF) |
| `integrations/` | `context7.py` (remote MCP client), `github_issues.py` (GitHub REST API, idempotency key, issue drafts) |
| `mcp_server.py` | Own MCP server over stdio (4 tools) |
| `pipeline/` | `data_prep.py`, `ingest.py`, `live_update.py` (Arbeitnow), `scheduler.py` (worker) |
| `resilience.py` | Tool timeout + structured errors, LLM retry + fallback, failure simulator |
| `runtime.py` | Per-session model, API key and user as context variables (reach the agent's tool threads) |
| `users.py` | SQLite accounts (bcrypt) and per-user memory |
| `monitoring.py` / `analytics.py` | Rotating log, token/cost tracker, structured events; pure aggregations for the Analytics page |
| `limits.py` | Rate limit and session budget |
| `guard.py` | Input guard: empty, length and prompt injection checks |
| `export.py` | Chat and plan exports (JSON, Markdown, CSV, PDF) |
| `prompts.py` | All system prompts (skill extraction, query translation, career coach, coverage, learning plan) |
| `config.py` | Paths, models, languages, thresholds, limits and `.env` settings |
| `evaluation/` | `language_check.py`, `security_check.py`, `failure_check.py`, `rag_eval.py`: repeatable checks that write reports to `docs/` |

### Message roles

Every LLM call keeps the roles separate:

| Role | Content | Where |
|---|---|---|
| `system` | Instructions and rules (from `prompts.py`), plus validated user preferences marked as user data | `agent.py` → `create_agent(system_prompt=build_system_prompt(...))` |
| `user` | The user's question; the CV only in the first user message, never in the system prompt | `ui/chat.py` (chat history) |
| `assistant` | The agent's answers, stored in the chat history for follow-up questions | `ui/chat.py` |
| `tool` | Tool results (`ToolMessage`), which the agent reads before it answers | `agent.py` |

Single LLM calls (skill extraction, query translation, coverage check, learning plan, Context7) always use a separate `SystemMessage` and `HumanMessage`.

---

## 🚀 Getting Started

The repo is a monorepo: the Python code is in `backend/` (Streamlit app and FastAPI); `docs/` and this README are at the root. Run every command below from `backend/`.

### 1. Install dependencies

```bash
cd backend
uv sync
```

### 2. Configure `.env`

```bash
cp .env.example .env
```

| Variable | Required? | What it does |
|---|---|---|
| `OPENROUTER_API_KEY` | Yes (or enter a key in the sidebar) | LLM and embedding calls via OpenRouter. Without any key, every page except Help and Analytics shows an error. |
| `CONTEXT7_API_KEY` | Optional | Sent as a header to Context7 for higher rate limits; Context7 also works without it. |
| `GITHUB_TOKEN` | Optional | Fine-grained token for creating learning plan issues (see below). |
| `GITHUB_REPO` | Optional | Target repository as `owner/name`. |
| `NEXTROLE_DEV` | Optional, not in `.env.example` | `NEXTROLE_DEV=1` shows the failure simulator in the sidebar (developer only). |

The app works without the optional keys: without `GITHUB_TOKEN` / `GITHUB_REPO` the "Create GitHub issue" and "Confirm & create" buttons are disabled with a hint, everything else works.

**Fine-grained GitHub token (Issues only, one repository):**
1. GitHub → *Settings* → *Developer settings* → *Personal access tokens* → *Fine-grained tokens* → *Generate new token*.
2. *Repository access*: **Only select repositories** → pick the one repository for your learning plan issues.
3. *Repository permissions*: **Issues: Read and write** (nothing else).
4. Put the token in `GITHUB_TOKEN` and the repository in `GITHUB_REPO` (e.g. `your-name/nextrole-learning-plan`).

The token is only sent as an `Authorization` header to the GitHub API and is never logged.

### 3. Build the knowledge base

Run from `backend/`:

```bash
uv run python -m nextrole.pipeline.data_prep          # download JobSet, keep the IT subset
uv run python -m nextrole.pipeline.ingest             # job_postings, skills, occupations
uv run python -m nextrole.pipeline.ingest --only-full # job_postings_full (used by agent and analysis)
uv run python -m nextrole.pipeline.live_update        # optional: live ads from Arbeitnow
```

### 4. Start the app

```bash
uv run streamlit run src/nextrole/app.py
```

Optional, the FastAPI backend (health check at http://localhost:8000/health):

```bash
uv run uvicorn nextrole.api.main:app --reload
```

Optional, for scheduled live updates (set the schedule on the *Live updates* page first):

```bash
uv run python -m nextrole.pipeline.scheduler   # stop with Ctrl+C
```

Optional, the own MCP server (normally started by the MCP client, see [docs/mcp.md](docs/mcp.md)):

```bash
uv run python -m nextrole.mcp_server
```

### 5. Open in the browser

http://localhost:8501

### 6. Sign up / sign in (optional)

- Without an account you are a **guest**: everything works, nothing is saved.
- **Register:** sidebar → *Log in / Register* → choose **Register** → username (3-30 characters: letters, digits,
  `.`, `_`, `-`), password (at least 8 characters, max. 72 bytes), repeat the password → **Register**. You are logged
  in right away.
- **Log in:** same expander → **Log in**. A failed login always shows the same message; max. 5 attempts per minute
  per session.
- The login lives in the Streamlit session: **a browser refresh logs you out** (no cookie).

---

## 🧪 Testing & quality

Run from `backend/`:

```bash
uv run pytest                                            # 367 unit + UI tests (AppTest), no API calls
uvx ruff check .                                         # lint the whole repo
uv run python -m nextrole.evaluation.failure_check       # recovery tests, no API calls -> docs/failure-tests.md
uv run python -m nextrole.evaluation.rag_eval            # A/B/C RAG evaluation (LLM calls) -> docs/rag-evaluation.md
uv run python -m nextrole.evaluation.rag_eval --only C   # only the hybrid row
uv run python -m nextrole.evaluation.language_check      # 5 languages -> docs/language-tests.md
uv run python -m nextrole.evaluation.security_check      # guard + CV injection -> docs/security-tests.md
```

`rag_eval` needs `job_postings_full` (`ingest --only-full`). External services are mocked in the tests
(fake chat model, `httpx.MockTransport` for GitHub).

---

## 📚 Knowledge Base

| Collection | Documents | Content |
|---|---|---|
| `job_postings` | 3,042 chunks | Job ad text, chunked; metadata `ad_id`, `esco_id`, `esco_label`, `chunk_index` |
| `job_postings_full` | 1,248 | 1 ad = 1 document (strategy A); used by the agent, the analysis and the occupation vote |
| `skills` | 690 | One ESCO skill per document; metadata `skill`, `ad_count` |
| `occupations` | 17 | One document per occupation with its skills by frequency; metadata `esco_id`, `esco_label`, `ad_count` |
| `live_postings` | ~230 (grows) | Live IT job ads from [Arbeitnow](https://www.arbeitnow.com), 1 ad = 1 document, id = Arbeitnow `slug`; metadata `source="arbeitnow"`, `url`, `title`, `company`, `location`, `created_at`, `remote`, `esco_label` / `esco_id` (majority vote over the 20 closest JobSet ads, no LLM), `first_seen` |

- **Dataset:** [Crisp-Unimib/JobSet](https://huggingface.co/datasets/Crisp-Unimib/JobSet), synthetic English job ads with ESCO skills, CC BY 4.0
- **IT subset:** 17 ISCO-08 codes, ads shorter than 200 chars removed → **1,248 ads**
- **Chunking:** `RecursiveCharacterTextSplitter`, chunk size 1000, overlap 200 (`job_postings` only)
- ⚠️ The data is synthetic: for learning and career orientation only, not for automated hiring decisions.
- **Live jobs from [Arbeitnow](https://www.arbeitnow.com)** (free public job board API, no key): JobSet stays the main
  knowledge base; live ads are stored separately in `live_postings` and searched only on request
  (`include_live=True` in `search_job_postings` / the chat tool `search_knowledge`; their own top k, listed after the
  JobSet hits, with source and URL).
  - **Update:** `uv run python -m nextrole.pipeline.live_update` or **Update now** on the *Live updates* page: up to 2 pages
    (600 ads), IT filter on title/tags, HTML stripped, upsert by slug (unchanged ads are not re-embedded).
  - **Schedule:** set interval (15 min / 1 h / 1 day) and target role on the *Live updates* page, then start the worker
    `uv run python -m nextrole.pipeline.scheduler`. Each run (and its digest of new ads matching the target role)
    is logged in `backend/data/schedule_history.json`.
  - Real ads are mostly from Germany/EU and often in German or French; the occupation is a vote over the 17 IT
    occupations of JobSet, so non-IT ads that pass the keyword filter (e.g. tag "Engineering") still get an IT label.

---

## ✅ Requirements Coverage

| Core requirement | Where | Evidence |
|---|---|---|
| Knowledge base for the domain | `pipeline/`, `backend/data/chroma_db/` | 5 collections from 1,248 IT job ads + live ads |
| Retrieval with embeddings, chunking, similarity search | `pipeline/ingest.py`, `rag/retriever.py`, `rag/hybrid.py` | Chunking 1000/200, full ads, vector + hybrid search; [RAG evaluation](docs/rag-evaluation.md) |
| Query translation + structured retrieval | `rag/query_translation.py`, `tools/job_search.py` | Translation + 3 variants; `esco_label` metadata filter; [language tests](docs/language-tests.md) 5/5 |
| At least 3 tool calls | `agent.py`, `tools/` | 9 agent tools of different types: LLM extraction (`extract_skills`), retrieval (`map_to_esco`, `search_job_postings`), Python calculation (`compute_skill_gap`), external API (Arbeitnow live ads); every call shown in the chat ("Tool calls" expander). GitHub and Context7 integrations run on the plan page |
| Domain specialisation + prompts | `prompts.py` | Career coach, skill extraction, coverage and learning plan prompts |
| Message roles (system / user / assistant / tool) | `prompts.py`, `agent.py`, `ui/chat.py`, `tools/` | System prompt as `system`, user input as `user`, model answers as `assistant`, tool results as `tool` messages; single LLM calls in `tools/` use `SystemMessage` + `HumanMessage`; see section "Message roles" |
| Context-aware answers | `agent.py`, `ui/chat.py` | Chat history is sent with every request, so follow-up questions work (e.g. "and how long will that take?") |
| Security measures for the domain | `guard.py`, `limits.py`, `prompts.py`, `users.py` | [Security tests](docs/security-tests.md) 7/7, rate limit + budget, bcrypt, privacy note |
| LangChain + OpenRouter | `tools/cv_skills.py` (`get_llm`), `rag/retriever.py` | `ChatOpenAI` / `OpenAIEmbeddings` with OpenRouter base URL |
| Error handling | `resilience.py`, all tools, UI pages | Timeouts, structured tool errors, retry + fallback model; [failure tests](docs/failure-tests.md) 7/7 |
| Input validation | `guard.py`, `ui/profile.py`, `users.py`, `mcp_server.py` | Chat/search guard, CV and role checks, credential rules; unit tests in `tests/` |
| Structured responses | `tools/`, `tools/learning_plan.py` | Pydantic results; plan with overview table, deliverables, evidence |
| Intuitive UI | `app.py`, `ui/` | 8 pages (Help first), example question buttons, sidebar language and model |
| Context and sources | `ui/chat.py`, `ui/plan.py` | "Sources" expanders with `ad_id` (or live URL), label, score, snippet |
| Tool call results | `ui/chat.py` | "Tool calls" expander with name, args and result |
| Progress indicators | `ui/chat.py`, `ui/plan.py`, `ui/knowledge.py` | Live `st.status` steps with durations, `st.spinner` |

| Optional task | Level | Status | Where to see it |
|---|---|---|---|
| E1 · Conversation history | Easy | ✅ | Chat history in the session; chat export (sidebar) |
| E2 · Visualisation of RAG process | Easy | ✅ | Knowledge base page: numbered RAG steps |
| E3 · Source citations in responses | Easy | ✅ | Chat cites `ad_id`s / live links; plan steps list evidence ads |
| E4 · Interactive help | Easy | ✅ | Help page + example question buttons |
| M1 · Multiple LLM models | Medium | ✅ | Sidebar "Model" (3 OpenRouter models) |
| M2 · Real-time data | Medium | ✅ | Live updates page (Arbeitnow) |
| M3 · Protect against prompt injection | Medium | ✅ | `guard.py` + system prompt rules + security tests |
| M4 · Memory / user accounts | Medium | ✅ | Log in / Register, My memory page |
| M5 · Token usage and cost display | Medium | ✅ | Under each answer + sidebar "Usage this session" |
| M6 · Visualisation of tool call results | Medium | ✅ | Skill gap metrics, clickable votes chart, selectable tables, plan cards; in the chat, tool calls appear live in a status box ("✓ extract_skills done") and as a readable summary under each answer (e.g. "→ 5 job ads retrieved") |
| M7 · Export (PDF, CSV, JSON) | Medium | ✅ | Plan page download buttons; chat export |
| M8 · Remote MCP integration | Medium | ✅ | Context7 on the plan page ([docs/mcp.md](docs/mcp.md)) |
| M9 · Rate limiting / budget | Medium | ✅ | 5 requests/min, USD 0.50 per session |
| M10 · Logging and monitoring | Medium | ✅ | `backend/logs/nextrole.log`, `backend/logs/events.jsonl` |
| H1 · Hybrid search | Hard | ✅ | Knowledge base checkbox, chat `search_knowledge` |
| H2 · A/B test | Hard | ✅ | Knowledge base "Compare chunking A/B"; [RAG evaluation](docs/rag-evaluation.md) |
| H3 · Scheduled updates | Hard | ✅ | Live updates page + `pipeline/scheduler.py` |
| H4 · Multi-language support | Hard | ✅ | EN/DE/ES/IT/FR via query translation |
| H5 · Analytics dashboard | Hard | ✅ | Analytics page |
| H6 · Own MCP server | Hard | ✅ | `mcp_server.py`, [docs/mcp.md](docs/mcp.md) |
| H7 · RAG evaluation | Hard | ✅ | `evaluation/rag_eval.py` (RAGAs), [report](docs/rag-evaluation.md) |

| Oleg's challenge | Status | Where to see it |
|---|---|---|
| 1 · Live application (public deploy, external tester, fix one usability issue) | ⏳ Open | – |
| 2 · Telegram / Slack bot | ⏳ Open | – |
| 3 · Remote MCP workflow | ✅ Done | Context7 resources on the plan page |
| 4 · Own MCP server | ✅ Done | `mcp_server.py`, Claude Code demo in [docs/mcp.md](docs/mcp.md) |
| 5 · Clickable tool results | ✅ Done | Part A: focused plan from selected skills; part B: click-to-compare chart |
| 6 · Editable workspace next to the chat | ⏳ Open | – |
| 7 · Live data + schedule | ✅ Done | Live updates page, scheduler worker |
| 8 · Accounts and memory | ✅ Done | Log in / Register, My memory |
| 9 · Handoff (problem, steps, evidence, open questions, export/ticket) | ⏳ Open | – |
| 10 · Change an external system with approval | ✅ Done | GitHub issues: preview + confirm on the plan page (part A) and from the chat (part B) |
| 11 · Recovery from failure | ✅ Done | Retry, fallback model, partial analysis; [failure tests](docs/failure-tests.md) |

---

## 👤 Accounts & memory

- **Guest mode** works without an account; nothing is saved.
- **Register / log in** in the sidebar (see [Getting Started](#6-sign-up--sign-in-optional)). Passwords are stored only
  as bcrypt hashes in `backend/data/users.db` (SQLite, created on first use). A failed login always shows the same message,
  whether the user exists or not; login attempts are limited per session. Logging out clears the whole session.
- **Memory across sessions** (per user, applied after login): `language`, `answer_length` (short | detailed),
  `target_role` and `note`. They go into the coach's system prompt as a "User preferences" block, marked as user data,
  not instructions; the applied preferences are shown under each answer.
- **How things get saved:** the coach saves only when you explicitly ask it to (e.g. *"Remember that I prefer detailed
  answers"*, tool `remember_preference`, shown in the tool calls); the profile page can remember your target role, and
  your CV **only with the opt-in "Remember my CV"**.
- **My memory** page (logged in): see, edit and delete each item, or **Delete all my data** (incl. the saved CV).
- Rate limit and budget stay per browser session, also when logged in.
- GitHub issue keys use a hash of the user id (guests share the key "guest").

> **Privacy:** everything is stored locally in `backend/data/users.db` (not in git, `*.db` is ignored), never sent anywhere
> except that preferences and the CV are part of the prompt sent to the LLM via OpenRouter when you use the chat or
> analysis. Passwords, hashes and memory values are never logged; analytics events contain metadata only, with the
> user as a hash. This is a learning project: there is no e-mail verification or password reset, so do not reuse an
> important password.

---

## 🛡️ Security

| Layer | Type | Protects against |
|---|---|---|
| Input guard (`guard.py`) | Regex + length check before any LLM call | Empty input, too long input (2,000 chars; chat and job ads 10,000 chars), known injection phrases ("ignore previous instructions", "you are now", "act as", …) |
| System prompt rules | Prompt | Off-topic requests (career topics only) and injections that pass the guard |
| CV as data | Prompt + message roles | Instructions hidden in the CV (CV only in the user message; only length-checked, max. 20,000 chars) |
| Structured output | Pydantic | Injected text changing the output format |
| No invented URLs | Prompt + post-filter | Invented URLs and course names; `ad_id`s and covered skills not in the input are removed |
| Rate limit + budget (`limits.py`) | Per session | Cost abuse: 5 requests/min, USD 0.50 budget; login attempts limited |
| Accounts (`users.py`) | bcrypt, same error message, per-user queries | Password leaks, user enumeration, reading another user's memory |
| Human-in-the-loop for GitHub | No create tool for the agent; preview + confirm | An LLM creating issues on its own; duplicates (idempotency key) |
| Secrets | `.env`, header only | `OPENROUTER_API_KEY`, own session key and `GITHUB_TOKEN` are never logged |
| MCP server input | `guard.check_user_input` on every text input | Injection or oversized input from an MCP client |
| Privacy note | UI | CV kept in the browser session; saved only with opt-in; sent to the LLM (via OpenRouter) only for analysis and chat |

Test report: [docs/security-tests.md](docs/security-tests.md)

---

## 🔍 Findings & Limitations

- **ESCO names differ from CV words:** "SQL" did not match "use query languages", so the gap listed SQL as missing → added an LLM coverage check before the gap calculation.
- **"AI Engineer" is not an ISCO occupation:** searching the occupations collection gave a wrong match → the occupation is chosen by majority vote over the top 20 job ad hits.
- **Chroma always returns a hit:** without a threshold, "FastAPI" became "Swift" → CV skills map to ESCO only if the distance is ≤ 0.8.
- **Speed:** an analysis takes some time, mostly two LLM calls (coverage check and learning plan); the duration of each step is shown live, and the same profile again is instant within the session.
- **Synthetic data:** JobSet ads are generated, so skill shares are indicative, not real market statistics.
- **Generation leftovers in JobSet:** some ads start with "Here is a rewritten job description..."; one ad contained only that line (removed by the 200-char minimum), others remain.
- **Placeholders in JobSet:** some ads contain template placeholders like "[Insert Salary]" (6 ads), "[Insert Date]" or "[Insert Location]".
- **ESCO lists marketing skills for "Web and multimedia developers":** e.g. "social media marketing techniques" and "plan digital marketing" appear in many of its ads, so they can show up in a web developer's gap.
- **The live digest matches by role, not by seniority:** new live ads are matched to the target role by vector distance (≤ 1.25); there is no seniority filter, so a junior gets senior ads too.
- **The scheduler worker needs a second terminal:** scheduled live updates run only while `uv run python -m nextrole.pipeline.scheduler` runs next to the app.
- **Regex guard:** it only catches known patterns; new phrasings rely on the system prompt layer.
- **Hybrid search is not always better:** it helps keyword queries ("SAP R3", "PHP") but had lower context recall for natural-language questions (0.50 vs. 0.75) → analysis and plan keep vector search.
- **Arbeitnow promo line:** Arbeitnow appends a rotating promo line, so every ad looked "updated" → content hash over normalized title, company, location and description without the promo line.
- **LLM added unselected skills to a focused plan** (4 steps for 2 selected skills) → a Python filter after the LLM call keeps only the selected skills and warns about selected skills without a step.
- **Evidence per role, not per skill:** job ads are retrieved for the target role, not for each skill, so many plan steps honestly show "no supporting ad".
- **CV skill extraction is not fully deterministic:** two analyses of the same CV can extract slightly different skills.
- **Max. 6 plan steps:** a full plan can leave missing skills out; the coverage caption names them.
- **Login is lost on browser refresh:** the login lives in the Streamlit session (no cookie).
- **GitHub idempotency key must not depend on LLM output:** the first key used plan content, so a regenerated plan would have created a duplicate → key = user + target role + ESCO skill name only.
- **Rate limit and budget are per browser session:** both are stored in the Streamlit session, so a new browser session starts at zero. A real fix needs server-side storage.
- **Some dependencies point the wrong way:** `tools/occupation.py` and `tools/job_search.py` import helpers from the pipeline scripts (`parse_skills`, `strip_html`), and the shared LLM client (`get_llm`, `invoke_structured`) lives in `tools/cv_skills.py`. Moving them to a shared module would make the dependencies cleaner.
- **The RAG evaluation is small and judges itself:** it uses only 8 questions, and the same model answers and judges. Strategy A (full ads) was chosen for answer quality (context precision 0.94, context recall 0.75), although its top-1 hit rate is lower (0.50 vs. 0.62 for chunks). The language tests ran on the chunked collection `job_postings`, not on `job_postings_full`, which the agent uses.
- **Large plan page, full CV in every chat turn:** `ui/plan.py` has about 700 lines (analysis, chart, plan, Context7 and GitHub issues in one page), and the chat sends the whole CV with every turn, which costs tokens.
- **Context7 suggestions can be off-topic** (for example clang-uml, a C++ tool, for object-oriented modelling), because an LLM maps the skill to a library. That is why the user chooses and confirms the library before "Add to plan".
- **Job ad extraction depends on the LLM:** which skills are extracted from an ad, and how they are named, can vary between runs.
- **No image-only PDFs or screenshots for job ads:** the chat reads text from PDF and TXT files only; a scanned PDF or a screenshot has no text to read.
- **The job ad result stays in the chat:** it is not used on the Skill gap & plan page, so there is no learning plan for a specific ad yet.
- **Strict coverage in the job ad comparison misses related skills.** Only the same skill, a direct synonym or an abbreviation counts. In the final test, "CI" and "GitHub Actions" did not count as "CI/CD", "Jest" and "Cypress" not as "test automation", and a React portfolio does not count as "application development". Next step: semantic matching with embeddings.
- **An uploaded job ad stays active for all following chat questions.** After a PDF upload, the agent uses the job ad path (tool gating, 3 tools) even for unrelated questions. The user has to remove the file or use "Clear chat". Next step: a visible "Job ad active" badge with a remove button.

---

## 🔭 Next Steps

- Oleg's challenges 1, 2, 6 and 9
- Evidence per skill: search job ads for each plan step instead of only for the role
- Persistent login (secure cookie / token) so a refresh keeps you signed in
- Larger RAG test set and a second judge model
- More stable skill extraction (e.g. reuse the extracted skills of the same CV; gpt-5-mini accepts no temperature setting)
- Filter JobSet generation leftovers ("Here is a rewritten job description...") in data prep
- Store rate limit and budget server-side (e.g. in SQLite per user or IP), so a new browser session does not reset them
- Move `get_llm` / `invoke_structured` into a shared `llm.py`, and `parse_skills` / `strip_html` out of the pipeline scripts into a shared module, so tools no longer import scripts
- Re-run the language tests on `job_postings_full`, the collection the agent uses
- Split `ui/plan.py` by moving the Context7 and GitHub issue parts into their own modules
- Send the CV only in the first chat turn and reuse the extracted skills and skill gap afterwards, to save tokens
- Use a compared job ad on the Skill gap & plan page (gap and learning plan for that specific ad)
- Read job ads from screenshots and image-only PDFs with a vision model
- v2 · FastAPI backend + Next.js frontend (the AI logic is already separate from the UI)

---

## 📚 Docs

| File | Content |
|---|---|
| [docs/decisions.md](docs/decisions.md) | Decision log: what, why, alternative and lesson for each step (Steps 1-43) |
| [docs/mcp.md](docs/mcp.md) | Own MCP server (tools, run, connect in Claude Code, demo) and the Context7 remote MCP workflow |
| [docs/rag-evaluation.md](docs/rag-evaluation.md) | RAG evaluation: full ads (A) vs. chunks (B) vs. hybrid (C), metrics and decision |
| [docs/rag-testset.json](docs/rag-testset.json) | The 8 test questions with reference skills used by `rag_eval.py` |
| [docs/failure-tests.md](docs/failure-tests.md) | Recovery tests with the failure simulator (7/7 passed) |
| [docs/language-tests.md](docs/language-tests.md) | Multi-language test: same question in 5 languages (5/5 passed) |
| [docs/security-tests.md](docs/security-tests.md) | Guard and CV injection tests (7/7 passed) |

---

## 👤 Author

**Jun** ([@junesdream](https://github.com/junesdream))
AI Engineering • Software & Full-Stack Development • Electronic Music
