# 🧭 NextRole

**Your RAG-powered career coach for moving into IT.**
NextRole is a career-transition assistant for career changers into IT: CV → skills → gap → learning plan with sources.

![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)
![Frontend](https://img.shields.io/badge/Frontend-Next.js-000000?logo=nextdotjs&logoColor=white)
![Backend](https://img.shields.io/badge/Backend-FastAPI-009688?logo=fastapi&logoColor=white)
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
1. Register or log in on the start page, then fill in **Profile** (CV, skills, target role). **Continue as guest** shows example data only.
2. Open **Skill gap** and compare your skills; click a bar in the occupation chart to compare with another occupation.
3. Open **Learning plan** and click **Analyze my profile**. Tick missing skills → **Update plan for selected skills**.
4. On a plan step, click **Create GitHub issue**, edit the preview, then **Confirm & create**.
5. Ask the **Chat** *"Show me job ads that fit my profile."* and open the details under the answer: tool calls appear when the agent used a tool, sources when it searched job ads or the knowledge base.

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
| 🗺️ **Structured learning plan** | Max. 6 steps, each with skill, why, one-sentence action, **deliverables** (checklist), duration in weeks and the job ads that mention the skill (`ad_id` + quote). An **overview table** (Skill · Weeks · Evidence) comes first; a **coverage caption** names missing skills that got no step. |
| 🎯 **Focused plan** (Oleg 5A) | Tick missing skills → **Update plan for selected skills**, or go back to the full plan. A Python filter keeps only steps for the selected skills; same selection = cached, no second LLM call. |
| 📈 **Click-to-compare chart** (Oleg 5B) | Click a bar in the occupation votes chart to see your gap against that occupation (no LLM call). The plan only changes when you click "Update plan". |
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
| ❓ **Help page** | How NextRole works, example questions (also as buttons in an empty chat). |
| 🤖 **Model choice** | GPT-5 mini (default), Claude Haiku 5.5 or Gemini 3.8 Flash via OpenRouter; optional own API key, kept in the browser tab (never logged or saved on the server). |
| 💰 **Token usage and cost** | Tokens and cost under every answer and per login session under the header. |
| 🚦 **Rate limit and budget** | 5 requests per minute and a USD 0.50 budget per account and UTC day, enforced by the API. |
| 📤 **Exports** | Chat as JSON / Markdown; learning plan as PDF / CSV / JSON (incl. deliverables and Context7 resources). |
| 👤 **Accounts and memory** | Register / log in; per-user preferences (language, answer length, target role, notes), opt-in saved CV, "My memory" page. Guest mode shows example data and saves nothing. |
| 📉 **Analytics dashboard** | Structured events (metadata only) → KPIs, cost per day, latency per step, tool usage, languages, occupations, guard and rate-limit blocks, failures, live updates and RAG quality. |
| 🩹 **Recovery from failure** (Oleg 11) | Every tool: 30 s timeout, structured error result. Every LLM call: 1 retry, then fallback model. Chat: "Incomplete: <tool> failed" + **Retry**. Learning plan: finished steps are kept, **Retry** resumes. Dev-only failure simulator. |
| 🛡️ **Security guard** | Empty, too long and typical prompt injection inputs are blocked before any LLM call. |
| 🔬 **RAG process visualization** | The knowledge base page shows question → detected language → English query → variants → hits, with an A/B and a hybrid checkbox. |
| ⏱️ **Live progress** | Agent and analysis steps appear live in a status box, each finished analysis step with its duration. |

---

## 🛠️ Tech Stack

- 🐍 **Python 3.12+**
- 📦 **uv**: package and environment management (`backend/` with `src/` layout)
- ⚡ **FastAPI**: API backend in `backend/src/nextrole/api/`, login with a server-side session cookie, live progress as Server-Sent Events
- ▲ **Next.js** (React, TypeScript, Tailwind CSS): web frontend in `frontend/`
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
- 🧪 **pytest** (backend, incl. API tests) and Node's test runner (frontend)
- 🧹 **Ruff**: linting

---

## 🏗️ Architecture

```mermaid
flowchart TD
    subgraph UI["Next.js frontend · frontend/ → FastAPI · api/"]
        help["Help"]
        profile["Profile"]
        chat["Chat"]
        plan["Skill gap · Learning plan"]
        kb["Knowledge base"]
        live["Live updates"]
        memory["My memory (logged in)"]
        analyticsPage["Analytics"]
    end

    guard["guard.py<br/>input guard"]
    limits["user_limits.py<br/>rate limit · daily budget"]
    profileCheck["profiles.py<br/>CV + target role validation"]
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
| `api/` | FastAPI app (`main.py`) and one router per area: auth, profile, skill gap, learning plan and its steps, chat, memory, knowledge, live updates, analytics, limits, AI choice, simulator, progress stream |
| `chat_turn.py` / `chat_history.py` | One chat turn around the agent (profile prefix, sources, issue drafts); the stored history per user |
| `learning_plans.py` / `profiles.py` / `sessions.py` | Stored learning plan, profile and login sessions per user |
| `file_text.py` / `tool_summary.py` | Text of uploaded files and the job ad message; one summary line per tool call |
| `agent.py` | LangChain v1 agent with 9 tools (3 in job ad turns); `run_chat` (CLI) and `run_chat_stream` (live UI events) |
| `analysis.py` | Fixed analysis pipeline with step timing, partial results and resume; occupation comparison for the chart |
| `tools/` | Domain tools: CV skills, ESCO mapping, occupation requirements, skill coverage, skill gap, job ad evidence per missing skill, job search, learning plan |
| `rag/` | `retriever.py` (Chroma), `query_translation.py` (language detection, translation, multi-query), `hybrid.py` (BM25 + RRF) |
| `integrations/` | `context7.py` (remote MCP client), `github_issues.py` (GitHub REST API, idempotency key, issue drafts) |
| `mcp_server.py` | Own MCP server over stdio (4 tools) |
| `pipeline/` | `data_prep.py`, `ingest.py`, `live_update.py` (Arbeitnow), `scheduler.py` (worker) |
| `resilience.py` | Tool timeout + structured errors, LLM retry + fallback, failure simulator |
| `runtime.py` | Per-session model, API key and user as context variables (reach the agent's tool threads) |
| `users.py` | SQLite accounts (bcrypt) and per-user memory |
| `monitoring.py` / `analytics.py` | Rotating log, token/cost tracker, structured events; pure aggregations for the Analytics page |
| `user_limits.py` / `limits.py` | Rate limit and daily budget per account; shared rate limit check |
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
| `user` | The user's question; the CV only in the first user message, never in the system prompt | `chat_turn.py` |
| `assistant` | The agent's answers, stored in the chat history for follow-up questions | `chat_turn.py`, `chat_history.py` |
| `tool` | Tool results (`ToolMessage`), which the agent reads before it answers | `agent.py` |

Single LLM calls (skill extraction, query translation, coverage check, learning plan, Context7) always use a separate `SystemMessage` and `HumanMessage`.

---

## 🚀 Getting Started

The repo is a monorepo: the Python code and the API are in `backend/`, the web app is in `frontend/`; `docs/` and this README are at the root. Run the `uv` commands from `backend/` and the `npm` commands from `frontend/`. You need [uv](https://docs.astral.sh/uv/) and Node.js 22.18 or newer.

### 1. Install dependencies

```bash
cd backend
uv sync
cd ../frontend
npm install
```

### 2. Configure `.env`

```bash
cp backend/.env.example backend/.env
cp frontend/.env.local.example frontend/.env.local   # URL of the API
```

The variables of `backend/.env`:

| Variable | Required? | What it does |
|---|---|---|
| `OPENROUTER_API_KEY` | Yes (or each user enters a key under *AI settings*) | LLM and embedding calls via OpenRouter. Without any key, actions that need the LLM answer with a clear error. |
| `CONTEXT7_API_KEY` | Optional | Sent as a header to Context7 for higher rate limits; Context7 also works without it. |
| `GITHUB_TOKEN` | Optional | Fine-grained token for creating learning plan issues (see below). |
| `GITHUB_REPO` | Optional | Target repository as `owner/name`. |
| `NEXTROLE_COOKIE_SECURE` | Set to `1` behind HTTPS | The login cookie is then only sent over HTTPS. |
| `NEXTROLE_REGISTRATION_CLOSED` | Optional | `1` closes registration; login keeps working. |
| `NEXTROLE_DEV` | Optional, not in `.env.example` | `NEXTROLE_DEV=1` shows the failure simulator under *AI settings* (developer only). |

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

The API, from `backend/` (health check at http://localhost:8000/health):

```bash
uv run uvicorn nextrole.api.main:app --reload
```

The web app, from `frontend/` in a second terminal:

```bash
npm run dev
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

http://localhost:3000 (use `localhost`, not `127.0.0.1`: the API allows only this origin, and the login cookie is not sent otherwise)

### 6. Sign up / sign in

- **Continue as guest** shows fixed example data on Profile, Skill gap, Learning plan and Chat; nothing is saved.
- **Register:** username (3-30 characters: letters, digits, `.`, `_`, `-`), password (at least 8 characters,
  max. 72 bytes), repeat the password. You are logged in right away.
- **Log in:** a failed login always shows the same message; login and register share a limit of 5 attempts per
  minute per client IP.
- The login is an HttpOnly session cookie that lasts 7 days.

---

## 🧪 Testing & quality

Run from `backend/`:

```bash
uv run pytest                                            # unit + API tests, no API calls
uvx ruff check .                                         # lint the whole repo
uv run python -m nextrole.evaluation.failure_check       # recovery tests, no API calls -> docs/failure-tests.md
uv run python -m nextrole.evaluation.rag_eval            # A/B/C RAG evaluation (LLM calls) -> docs/rag-evaluation.md
uv run python -m nextrole.evaluation.rag_eval --only C   # only the hybrid row
uv run python -m nextrole.evaluation.language_check      # 5 languages -> docs/language-tests.md
uv run python -m nextrole.evaluation.security_check      # guard + CV injection -> docs/security-tests.md
```

`rag_eval` needs `job_postings_full` (`ingest --only-full`). External services are mocked in the tests
(fake chat model, `httpx.MockTransport` for GitHub). The frontend checks run from `frontend/`: `npm test` and `npm run lint`.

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
| At least 3 tool calls | `agent.py`, `tools/` | 9 agent tools of different types: LLM extraction (`extract_skills`), retrieval (`map_to_esco`, `search_job_postings`), Python calculation (`compute_skill_gap`), external API (Arbeitnow live ads); every call shown in the chat ("Tool calls" details). GitHub and Context7 integrations run on the learning plan page |
| Domain specialisation + prompts | `prompts.py` | Career coach, skill extraction, coverage and learning plan prompts |
| Message roles (system / user / assistant / tool) | `prompts.py`, `agent.py`, `chat_turn.py`, `tools/` | System prompt as `system`, user input as `user`, model answers as `assistant`, tool results as `tool` messages; single LLM calls in `tools/` use `SystemMessage` + `HumanMessage`; see section "Message roles" |
| Context-aware answers | `agent.py`, `chat_turn.py` | Chat history is sent with every request, so follow-up questions work (e.g. "and how long will that take?") |
| Security measures for the domain | `guard.py`, `limits.py`, `prompts.py`, `users.py` | [Security tests](docs/security-tests.md) 7/7, rate limit + budget, bcrypt, privacy note |
| LangChain + OpenRouter | `tools/cv_skills.py` (`get_llm`), `rag/retriever.py` | `ChatOpenAI` / `OpenAIEmbeddings` with OpenRouter base URL |
| Error handling | `resilience.py`, all tools, `api/` | Timeouts, structured tool errors, retry + fallback model; [failure tests](docs/failure-tests.md) 7/7 |
| Input validation | `guard.py`, `profiles.py`, `users.py`, `mcp_server.py` | Chat/search guard, CV and role checks, credential rules; unit tests in `tests/` |
| Structured responses | `tools/`, `tools/learning_plan.py` | Pydantic results; plan with overview table, deliverables, evidence |
| Intuitive UI | `frontend/` | Next.js pages with a header (language, AI settings, light/dark), example question buttons, guest mode |
| Context and sources | `chat_turn.py`, `frontend/` | Sources with `ad_id` (or live URL), label, score, snippet |
| Tool call results | `tool_summary.py`, `frontend/` | Tool calls with name, summary, args and result |
| Progress indicators | `api/progress.py`, `frontend/` | Live steps with durations over Server-Sent Events |

| Optional task | Level | Status | Where to see it |
|---|---|---|---|
| E1 · Conversation history | Easy | ✅ | Chat history stored per account; chat export |
| E2 · Visualisation of RAG process | Easy | ✅ | Knowledge base page: numbered RAG steps |
| E3 · Source citations in responses | Easy | ✅ | Chat cites `ad_id`s / live links; plan steps list evidence ads |
| E4 · Interactive help | Easy | ✅ | Help page + example question buttons |
| M1 · Multiple LLM models | Medium | ✅ | "AI settings" in the header (3 OpenRouter models) |
| M2 · Real-time data | Medium | ✅ | Live updates page (Arbeitnow) |
| M3 · Protect against prompt injection | Medium | ✅ | `guard.py` + system prompt rules + security tests |
| M4 · Memory / user accounts | Medium | ✅ | Log in / Register, My memory page |
| M5 · Token usage and cost display | Medium | ✅ | Under each answer + "Usage this session" under the header |
| M6 · Visualisation of tool call results | Medium | ✅ | Skill gap lists, clickable votes chart, skill checkboxes, plan cards; in the chat, tool calls appear live while they run and as a readable summary under each answer (e.g. "→ 5 job ads retrieved") |
| M7 · Export (PDF, CSV, JSON) | Medium | ✅ | Learning plan download buttons; chat export |
| M8 · Remote MCP integration | Medium | ✅ | Context7 on the plan page ([docs/mcp.md](docs/mcp.md)) |
| M9 · Rate limiting / budget | Medium | ✅ | 5 requests/min, USD 0.50 per account and day |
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

- **Guest mode** shows example data without an account; nothing is saved.
- **Register / log in** on the start page (see [Getting Started](#6-sign-up--sign-in)). Passwords are stored only
  as bcrypt hashes in `backend/data/users.db` (SQLite, created on first use). A failed login always shows the same message,
  whether the user exists or not; login attempts are limited per client IP. Logging out ends the session on the server.
- **Memory across sessions** (per user, applied after login): `language`, `answer_length` (short | detailed),
  `target_role` and `note`. They go into the coach's system prompt as a "User preferences" block, marked as user data,
  not instructions; the applied preferences are shown under each answer.
- **How things get saved:** the coach saves only when you explicitly ask it to (e.g. *"Remember that I prefer detailed
  answers"*, tool `remember_preference`, shown in the tool calls); the profile page can remember your target role, and
  your CV **only with the opt-in "Remember my CV"**.
- **My memory** page (logged in): see, edit and delete each item, or **Delete all my data** (incl. the saved CV).
- The profile skills, the learning plan and the chat history are stored per account too; **Delete all my data** removes them.
- Rate limit and daily budget are counted per account.
- GitHub issue keys use a hash of the user id.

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
| No invented URLs | Prompt + post-filter | Invented URLs and course names; covered skills not in the input are removed; evidence `ad_id`s are set by code, and a quote must be in the ad |
| Rate limit + budget (`user_limits.py`) | Per account | Cost abuse: 5 requests/min, USD 0.50 per day; login attempts limited per IP |
| Accounts (`users.py`) | bcrypt, same error message, per-user queries | Password leaks, user enumeration, reading another user's memory |
| Human-in-the-loop for GitHub | No create tool for the agent; preview + confirm | An LLM creating issues on its own; duplicates (idempotency key) |
| Secrets | `.env`, header only | `OPENROUTER_API_KEY`, a user's own key and `GITHUB_TOKEN` are never logged |
| MCP server input | `guard.check_user_input` on every text input | Injection or oversized input from an MCP client |
| Privacy note | UI | CV stored only with opt-in; sent to the LLM (via OpenRouter) only for analysis and chat |

Test report: [docs/security-tests.md](docs/security-tests.md)

---

## 🔍 Findings & Limitations

- **ESCO names differ from CV words:** "SQL" did not match "use query languages", so the gap listed SQL as missing → added an LLM coverage check before the gap calculation.
- **"AI Engineer" is not an ISCO occupation:** searching the occupations collection gave a wrong match → the occupation is chosen by majority vote over the top 20 job ad hits.
- **Chroma always returns a hit:** without a threshold, "FastAPI" became "Swift" → CV skills map to ESCO only if the distance is ≤ 0.8.
- **Speed:** an analysis takes some time, mostly the LLM calls (coverage check, evidence check, learning plan); the duration of each step is shown live, and a saved plan is shown again without a new call.
- **Synthetic data:** JobSet ads are generated, so skill shares are indicative, not real market statistics.
- **Generation leftovers in JobSet:** some ads start with "Here is a rewritten job description..."; one ad contained only that line (removed by the 200-char minimum), others remain.
- **Placeholders in JobSet:** some ads contain template placeholders like "[Insert Salary]" (6 ads), "[Insert Date]" or "[Insert Location]".
- **ESCO lists marketing skills for "Web and multimedia developers":** e.g. "social media marketing techniques" and "plan digital marketing" appear in many of its ads, so they can show up in a web developer's gap.
- **The live digest matches by role, not by seniority:** new live ads are matched to the target role by vector distance (≤ 1.25); there is no seniority filter, so a junior gets senior ads too.
- **The scheduler worker needs its own terminal:** scheduled live updates run only while `uv run python -m nextrole.pipeline.scheduler` runs next to the app.
- **Regex guard:** it only catches known patterns; new phrasings rely on the system prompt layer.
- **Hybrid search is not always better:** it helps keyword queries ("SAP R3", "PHP") but had lower context recall for natural-language questions (0.50 vs. 0.75) → analysis and plan keep vector search.
- **Arbeitnow promo line:** Arbeitnow appends a rotating promo line, so every ad looked "updated" → content hash over normalized title, company, location and description without the promo line.
- **LLM added unselected skills to a focused plan** (4 steps for 2 selected skills) → a Python filter after the LLM call keeps only the selected skills and warns about selected skills without a step.
- **Evidence per skill is not exhaustive for other wordings:** every ad of the matched occupation is searched for the skill name, but if none names it, only the 4 closest ads are checked by the LLM before the app says "no supporting ad". A name match is not judged for meaning (e.g. "no Docker needed" counts).
- **CV skill extraction is not fully deterministic:** two analyses of the same CV can extract slightly different skills.
- **Max. 6 plan steps:** a full plan can leave missing skills out; the coverage caption names them.
- **GitHub idempotency key must not depend on LLM output:** the first key used plan content, so a regenerated plan would have created a duplicate → key = user + target role + ESCO skill name only.
- **The limits are per account:** anyone who can register a new account gets a new budget. The login limit and the per-user locks live in memory, so they are per API process.
- **The RAG evaluation is small and judges itself:** it uses only 8 questions, and the same model answers and judges. Strategy A (full ads) was chosen for answer quality (context precision 0.94, context recall 0.75), although its top-1 hit rate is lower (0.50 vs. 0.62 for chunks). The language tests ran on the chunked collection `job_postings`, not on `job_postings_full`, which the agent uses.
- **Full CV in every chat turn:** the chat sends the whole CV with every turn, which costs tokens.
- **Context7 suggestions can be off-topic** (for example clang-uml, a C++ tool, for object-oriented modelling), because an LLM maps the skill to a library. That is why the user chooses and confirms the library before "Add to plan".
- **Job ad extraction depends on the LLM:** which skills are extracted from an ad, and how they are named, can vary between runs.
- **No image-only PDFs or screenshots for job ads:** the chat reads text from PDF and TXT files only; a scanned PDF or a screenshot has no text to read.
- **No learning plan for a specific job ad yet:** the job ad comparison is not used for the learning plan.
- **Related skills can still be missed.** Equal names, similar names (embedding similarity, `SKILL_MATCH_MIN_SIMILARITY`) and, for required skills, an LLM check count; in the job ad comparison that check accepts only the same skill, a direct synonym or an abbreviation. Name similarity does not know that a tool belongs to a practice, so "Jest" may not count as "test automation". The threshold is not measured yet: run `uv run python -m nextrole.evaluation.skill_match_eval`.

---

## 🔭 Next Steps

- Oleg's challenges 1, 2, 6 and 9
- Larger RAG test set and a second judge model
- More stable skill extraction (e.g. reuse the extracted skills of the same CV; gpt-5-mini accepts no temperature setting)
- Filter JobSet generation leftovers ("Here is a rewritten job description...") in data prep
- Re-run the language tests on `job_postings_full`, the collection the agent uses
- Send the CV only in the first chat turn and reuse the extracted skills and skill gap afterwards, to save tokens
- A learning plan for a specific job ad
- Read job ads from screenshots and image-only PDFs with a vision model

---

## 📚 Docs

| File | Content |
|---|---|
| [docs/decisions.md](docs/decisions.md) | Decision log: what, why, alternative and lesson for each step |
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
