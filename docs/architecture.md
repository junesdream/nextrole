# Architecture and knowledge base

[← README](../README.md)

The repo is a monorepo: the Python code and the API are in `backend/`, the web app is in `frontend/`, docs are in `docs/`.

## Tech stack

- **Backend:** Python, FastAPI, LangChain, SQLite, uv
- **Frontend:** Next.js, React, TypeScript, Tailwind CSS
- **AI:** OpenRouter, Chroma, BM25
- **Quality:** pytest, Node test runner, Ruff

## Overview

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

## Ingestion pipeline (one-time)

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

## Modules

| File | Responsibility |
|---|---|
| `api/` | FastAPI app (`main.py`) and one router per area: auth, profile, skill gap, learning plan and its steps, chat, memory, knowledge, live updates, analytics, limits, AI choice, simulator, progress stream. Login uses a server-side session cookie; live progress is sent as Server-Sent Events |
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
| `evaluation/` | Repeatable checks (language, security, failure, RAG, skill matching) that write reports to `docs/` |

## Message roles

Every LLM call keeps the roles separate:

| Role | Content | Where |
|---|---|---|
| `system` | Instructions and rules (from `prompts.py`), plus validated user preferences marked as user data | `agent.py` → `create_agent(system_prompt=build_system_prompt(...))` |
| `user` | The user's question; the CV only in the first user message, never in the system prompt | `chat_turn.py` |
| `assistant` | The agent's answers, stored in the chat history for follow-up questions | `chat_turn.py`, `chat_history.py` |
| `tool` | Tool results (`ToolMessage`), which the agent reads before it answers | `agent.py` |

Single LLM calls (skill extraction, query translation, coverage check, learning plan, Context7) always use a separate `SystemMessage` and `HumanMessage`.

## Knowledge base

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

### Live jobs

[Arbeitnow](https://www.arbeitnow.com) is a free public job board API (no key). JobSet stays the main knowledge base; live ads are stored separately in `live_postings` and searched only on request (`include_live=True` in `search_job_postings` / the chat tool `search_knowledge`; their own top k, listed after the JobSet hits, with source and URL).

- **Update:** `uv run python -m nextrole.pipeline.live_update` or **Update now** on the *Live updates* page: up to 2 pages (600 ads), IT filter on title/tags, HTML stripped, upsert by slug (unchanged ads are not re-embedded).
- **Schedule:** set interval (15 min / 1 h / 1 day) and target role on the *Live updates* page, then start the worker `uv run python -m nextrole.pipeline.scheduler`. Each run (and its digest of new ads matching the target role) is logged in `backend/data/schedule_history.json`.
- Real ads are mostly from Germany/EU and often in German or French; the occupation is a vote over the 17 IT occupations of JobSet, so non-IT ads that pass the keyword filter (e.g. tag "Engineering") still get an IT label.
