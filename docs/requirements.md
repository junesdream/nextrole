# Course requirements coverage

[← README](../README.md)

## Core requirements

| Core requirement | Where | Evidence |
|---|---|---|
| Knowledge base for the domain | `pipeline/`, `backend/data/chroma_db/` | 5 collections from 1,248 IT job ads + live ads |
| Retrieval with embeddings, chunking, similarity search | `pipeline/ingest.py`, `rag/retriever.py`, `rag/hybrid.py` | Chunking 1000/200, full ads, vector + hybrid search; [RAG evaluation](rag-evaluation.md) |
| Query translation + structured retrieval | `rag/query_translation.py`, `tools/job_search.py` | Translation + 3 variants; `esco_label` metadata filter; [language tests](language-tests.md) 5/5 |
| At least 3 tool calls | `agent.py`, `tools/` | 9 agent tools of different types: LLM extraction (`extract_skills`), retrieval (`map_to_esco`, `search_job_postings`), Python calculation (`compute_skill_gap`), external API (Arbeitnow live ads); every call shown in the chat ("Tool calls" details). GitHub and Context7 integrations run on the learning plan page |
| Domain specialisation + prompts | `prompts.py` | Career coach, skill extraction, coverage and learning plan prompts |
| Message roles (system / user / assistant / tool) | `prompts.py`, `agent.py`, `chat_turn.py`, `tools/` | See [message roles](architecture.md#message-roles) |
| Context-aware answers | `agent.py`, `chat_turn.py` | Chat history is sent with every request, so follow-up questions work (e.g. "and how long will that take?") |
| Security measures for the domain | `guard.py`, `limits.py`, `prompts.py`, `users.py` | [Security tests](security-tests.md) 7/7, rate limit + budget, bcrypt, privacy note |
| LangChain + OpenRouter | `tools/cv_skills.py` (`get_llm`), `rag/retriever.py` | `ChatOpenAI` / `OpenAIEmbeddings` with OpenRouter base URL |
| Error handling | `resilience.py`, all tools, `api/` | Timeouts, structured tool errors, retry + fallback model; [failure tests](failure-tests.md) 7/7 |
| Input validation | `guard.py`, `profiles.py`, `users.py`, `mcp_server.py` | Chat/search guard, CV and role checks, credential rules; unit tests in `tests/` |
| Structured responses | `tools/`, `tools/learning_plan.py` | Pydantic results; plan with overview table, deliverables, evidence |
| Intuitive UI | `frontend/` | Next.js pages with a header (language, AI settings, light/dark), example question buttons, guest mode |
| Context and sources | `chat_turn.py`, `frontend/` | Sources with `ad_id` (or live URL), label, score, snippet |
| Tool call results | `tool_summary.py`, `frontend/` | Tool calls with name, summary, args and result |
| Progress indicators | `api/progress.py`, `frontend/` | Live steps with durations over Server-Sent Events |

## Optional tasks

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
| M8 · Remote MCP integration | Medium | ✅ | Context7 on the plan page ([mcp.md](mcp.md)) |
| M9 · Rate limiting / budget | Medium | ✅ | 5 requests/min, USD 0.50 per account and day |
| M10 · Logging and monitoring | Medium | ✅ | `backend/logs/nextrole.log`, `backend/logs/events.jsonl` |
| H1 · Hybrid search | Hard | ✅ | Knowledge base checkbox, chat `search_knowledge` |
| H2 · A/B test | Hard | ✅ | Knowledge base "Compare chunking A/B"; [RAG evaluation](rag-evaluation.md) |
| H3 · Scheduled updates | Hard | ✅ | Live updates page + `pipeline/scheduler.py` |
| H4 · Multi-language support | Hard | ✅ | EN/DE/ES/IT/FR via query translation |
| H5 · Analytics dashboard | Hard | ✅ | Analytics page |
| H6 · Own MCP server | Hard | ✅ | `mcp_server.py`, [mcp.md](mcp.md) |
| H7 · RAG evaluation | Hard | ✅ | `evaluation/rag_eval.py` (RAGAs), [report](rag-evaluation.md) |

## Oleg's challenges

| Challenge | Status | Where to see it |
|---|---|---|
| 1 · Live application (public deploy, external tester, fix one usability issue) | ⏳ Open | – |
| 2 · Telegram / Slack bot | ⏳ Open | – |
| 3 · Remote MCP workflow | ✅ Done | Context7 resources on the plan page |
| 4 · Own MCP server | ✅ Done | `mcp_server.py`, Claude Code demo in [mcp.md](mcp.md) |
| 5 · Clickable tool results | ✅ Done | Part A: focused plan from selected skills; part B: click-to-compare chart |
| 6 · Editable workspace next to the chat | ⏳ Open | – |
| 7 · Live data + schedule | ✅ Done | Live updates page, scheduler worker |
| 8 · Accounts and memory | ✅ Done | Log in / Register, My memory |
| 9 · Handoff (problem, steps, evidence, open questions, export/ticket) | ⏳ Open | – |
| 10 · Change an external system with approval | ✅ Done | GitHub issues: preview + confirm on the plan page (part A) and from the chat (part B) |
| 11 · Recovery from failure | ✅ Done | Retry, fallback model, partial analysis; [failure tests](failure-tests.md) |
