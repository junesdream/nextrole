# Features, accounts and security

[← README](../README.md)

## 2-minute demo path

1. Register or log in on the start page, then fill in **Profile** (CV, skills, target role). **Continue as guest** shows example data only.
2. Open **Skill gap** and compare your skills; click a bar in the occupation chart to compare with another occupation.
3. Open **Learning plan** and click **Analyze my profile**. Tick missing skills → **Update plan for selected skills**.
4. On a plan step, click **Create GitHub issue**, edit the preview, then **Confirm & create**.
5. Ask the **Chat** *"Show me job ads that fit my profile."* and open the details under the answer: tool calls appear when the agent used a tool, sources when it searched job ads or the knowledge base.

Every step shows its evidence or says "no supporting ad", tool results are clickable, and nothing is written to GitHub without your approval. CV and questions are sent to the LLM via OpenRouter.

## RAG and analysis

| Feature | Description |
|---|---|
| 🔎 **RAG with query translation** | One LLM call detects the language, translates the question to English and writes 3 search variants (multi-query); results are merged, best hit per ad. |
| 🗂️ **Structured retrieval** | Chroma metadata filters (`esco_label`) limit the search to one occupation; every JobSet document keeps its `ad_id`; live ads are identified by slug and URL. |
| 🧪 **RAG evaluation + A/B + hybrid search** | `rag_eval.py`: hit rate + 4 RAGAs metrics for A = full ads, B = chunks 1000/200, C = hybrid (BM25 + vector, Reciprocal Rank Fusion). Agent and analysis use A; chat `search_knowledge` and the knowledge base page use hybrid ([report](rag-evaluation.md)). |
| 🏷️ **ESCO skill mapping** | CV skills are mapped to ESCO skill names (one batch embedding call, distance threshold 0.8). |
| 📊 **Skill gap + coverage check** | An LLM marks required skills already covered by your skills (e.g. "SQL" covers "use query languages") before a deterministic gap calculation. |
| 🗺️ **Structured learning plan** | Max. 6 steps, each with skill, why, one-sentence action, **deliverables** (checklist), duration in weeks and the job ads that mention the skill (`ad_id` + quote). An **overview table** (Skill · Weeks · Evidence) comes first; a **coverage caption** names missing skills that got no step. |
| 🎯 **Focused plan** | Tick missing skills → **Update plan for selected skills**, or go back to the full plan. A Python filter keeps only steps for the selected skills; same selection = cached, no second LLM call. |
| 📈 **Click-to-compare chart** | Click a bar in the occupation votes chart to see your gap against that occupation (no LLM call). The plan only changes when you click "Update plan". |
| 🌍 **Multi-language** | English, Deutsch, Español, Italiano, Français; the knowledge base stays English, answers come in your chosen language. |

## Agent and integrations

| Feature | Description |
|---|---|
| 🧰 **9 agent tools** | LangChain v1 `create_agent` picks the tools itself: `extract_skills`, `map_to_esco`, `get_occupation_requirements`, `compute_skill_gap`, `compare_with_job_ad`, `search_job_postings`, `search_knowledge`, `remember_preference`, `propose_github_issue`. Every call and result is shown in the chat. |
| 📄 **Compare your CV with a specific job ad** (chat) | Paste a job ad into the chat or attach it as PDF/TXT ("What do I still need to learn for this job?"). In that turn the agent only gets `extract_skills`, `map_to_esco` and `compare_with_job_ad`. The ad's skills are extracted freely (must-have vs. nice-to-have, translated to English), matched via ESCO internally and shown under their original ad names; a strict coverage check counts only direct synonyms, not related tools. |
| 🐙 **GitHub issues with preview & approval** | **Plan page:** "Create GitHub issue" per step → editable preview (no API call) → **Confirm & create** → link. **Chat:** the agent's `propose_github_issue` only drafts; the preview form appears under the answer and only your click creates the issue. The agent has no create tool. Idempotency key (user + target role + skill) as a hidden marker → never a duplicate ("Already exists: #n"). |
| 📚 **Context7 learning resources** (remote MCP) | Per plan step: **Find learning resources (Context7)** → LLM maps the skill to a library (or "none") → up to 3 candidates → you pick one, edit the link text → **Add to plan** (also in the exports). |
| 🔌 **Own MCP server** | `mcp_server.py` (stdio) exposes `search_job_postings`, `get_occupation_requirements`, `map_to_esco`, `compute_skill_gap` to any MCP client, e.g. Claude Code ([mcp.md](mcp.md)). |
| 📰 **Live updates** | Real IT ads from [Arbeitnow](https://www.arbeitnow.com) in a separate collection; **Update now** or a scheduled worker with run history and a digest of new ads for your target role. |

## App, safety and operations

| Feature | Description |
|---|---|
| ❓ **Help page** | How NextRole works, example questions (also as buttons in an empty chat). |
| 🤖 **Model choice** | GPT-5 mini (default), Claude Haiku 5.5 or Gemini 3.8 Flash via OpenRouter; optional own API key, kept in the browser tab (never logged or saved on the server). |
| 💰 **Token usage and cost** | Tokens and cost under every answer and per login session under the header. |
| 🚦 **Rate limit and budget** | 5 requests per minute and a USD 0.50 budget per account and UTC day, enforced by the API. |
| 📤 **Exports** | Chat as JSON / Markdown; learning plan as PDF / CSV / JSON (incl. deliverables and Context7 resources). |
| 👤 **Accounts and memory** | Register / log in; per-user preferences (language, answer length, target role, notes), opt-in saved CV, "My memory" page. Guest mode shows example data and saves nothing. |
| 📉 **Analytics dashboard** | Structured events (metadata only) → KPIs, cost per day, latency per step, tool usage, languages, occupations, guard and rate-limit blocks, failures, live updates and RAG quality. |
| 🩹 **Recovery from failure** | Every tool: 30 s timeout, structured error result. Every LLM call: 1 retry, then fallback model. Chat: "Incomplete: <tool> failed" + **Retry**. Learning plan: finished steps are kept, **Retry** resumes. Dev-only failure simulator. |
| 🛡️ **Security guard** | Empty, too long and typical prompt injection inputs are blocked before any LLM call. |
| 🔬 **RAG process visualization** | The knowledge base page shows question → detected language → English query → variants → hits, with an A/B and a hybrid checkbox. |
| ⏱️ **Live progress** | Agent and analysis steps appear live in a status box, each finished analysis step with its duration. |

## Accounts and memory

- **Guest mode** shows example data without an account; nothing is saved.
- **Register / log in** on the start page (see [setup](setup.md#sign-up-and-sign-in)). Passwords are stored only as bcrypt hashes in `backend/data/users.db` (SQLite, created on first use). A failed login always shows the same message, whether the user exists or not; login attempts are limited per client IP. Logging out ends the session on the server.
- **Memory across sessions** (per user, applied after login): `language`, `answer_length` (short | detailed), `target_role` and `note`. They go into the coach's system prompt as a "User preferences" block, marked as user data, not instructions; the applied preferences are shown under each answer.
- **How things get saved:** the coach saves only when you explicitly ask it to (e.g. *"Remember that I prefer detailed answers"*, tool `remember_preference`, shown in the tool calls); the profile page can remember your target role, and your CV **only with the opt-in "Remember my CV"**.
- **My memory** page (logged in): see, edit and delete each item, or **Delete all my data** (incl. the saved CV).
- The profile skills, the learning plan and the chat history are stored per account too; **Delete all my data** removes them.
- Rate limit and daily budget are counted per account.
- GitHub issue keys use a hash of the user id.

> **Privacy:** everything is stored locally in `backend/data/users.db` (not in git, `*.db` is ignored), never sent anywhere except that preferences and the CV are part of the prompt sent to the LLM via OpenRouter when you use the chat or analysis. Passwords, hashes and memory values are never logged; analytics events contain metadata only, with the user as a hash. This is a learning project: there is no e-mail verification or password reset, so do not reuse an important password.

## Security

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

Test report: [security-tests.md](security-tests.md)
