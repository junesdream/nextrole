# Decision Log

All decisions made by me, 2026-10-20/21.

## Step 1: Idea
- What: NextRole, a career-transition assistant (CV -> skills -> gap -> learning plan with sources), with RAG as the core.
- Why: Useful real-world problem; STL feedback: an MVP is enough. Serves the applicant only (EU AI Act).
- Alternative: Music app, Saju app.
- Learned: Keep the scope to an MVP and build around RAG.

## Step 2: Frontend
- What: Streamlit; AI logic in separate modules.
- Why: Fast to build; FastAPI + Next.js can be added later.
- Alternative: Next.js + FastAPI (more time).
- Learned: Separating UI from AI logic keeps the frontend replaceable.

## Step 3: Dataset
- What: Crisp-Unimib/JobSet (15,469 synthetic English job ads, CC BY 4.0).
- Why: ESCO download links were broken; STL approved.
- Alternative: ESCO download.
- Learned: Check data availability early; synthetic data is not for automated hiring.

## Step 4: Setup
- What: uv src layout (`uv init --package`), `.env` + `.env.example`, `.gitignore`.
- Why: Clean package structure and reproducible environment.
- Alternative: venv + `requirements.txt`.
- Learned: Sprint 1 review lesson: use a `src/` structure, no `__pycache__` in the repo.

## Step 5: Data prep
- What: IT subset with 17 ISCO codes = 1,249 ads.
- Why: Focus the knowledge base on IT roles.
- Alternative: Broader code list (excluded: 2434, 2149, 2151-2153, 3521, 3522).
- Learned: Included codes: 2511-2514, 2519, 2521-2523, 2529, 2120, 1330, 2356, 3511-3514, 2166. Run: `uv run python -m nextrole.pipeline.data_prep`

## Step 6: Project structure
- What: One-time data scripts in `src/nextrole/pipeline/`.
- Why: Scripts can use package imports.
- Alternative: `scripts/` outside `src` (breaks package imports).
- Learned: Run scripts as modules with `python -m`.

## Step 7: Multi-language (core query translation + H4)
- What: Multi-query + translation to English, English KB, language detection, UI language EN/DE/ES/IT/FR, answer in the chosen language.
- Why: One English KB serves all languages.
- Alternative: Multilingual embeddings only; German data (too much work).
- Learned: Translate the query, not the knowledge base.

## Step 8: Embedding model
- What: `openai/text-embedding-3-small` via OpenRouter.
- Why: Task requires LangChain + OpenRouter; no model prescribed.
- Alternative: Local sentence-transformers.
- Learned: One provider (OpenRouter) for both LLM and embeddings keeps setup simple.

## Step 9: Collections
- What: `job_postings`, `skills`, `occupations`, all derived from JobSet.
- Why: Each RAG tool gets its own data source; no extra downloads needed.
- Alternative: `job_postings` only (tools would have no data).
- Learned: JobSet already contains ESCO skills per ad, so one CSV feeds all three collections.

## Step 10: Vector DB
- What: Chroma (`langchain-chroma`), stored locally in `data/chroma_db/`.
- Why: Built-in metadata filters (structured retrieval), no server needed.
- Alternative: FAISS (weak filtering), Qdrant/Pinecone (server or cloud setup).
- Learned: Learned: Metadata filters are what makes retrieval "structured"; Chroma supports them without extra setup.

## Step 11: Chunking
- What: job_postings split with RecursiveCharacterTextSplitter (chunk_size=1000, chunk_overlap=200); skills and occupations not split.
- Why: Ads average 1,758 chars (max 3,884) -> about 2 chunks per ad; metadata keeps each chunk linked to its ad.
- Alternative: 1 ad = 1 chunk (no real chunking), 500/100 (too fragmented).
- Learned: Measure the text lengths first, then choose chunk size and overlap; overlap keeps sentences that cross a chunk border.

## Step 12: Data quality
- What: Remove ads shorter than 200 chars in data_prep.py (MIN_AD_LENGTH in config.py) -> 1,248 ads.
- Why: One synthetic ad only contained "Here is your rewritten job description." and would be a useless search hit.
- Alternative: Keep all ads.
- Learned: Check the data before embedding; clean it in the data prep step, not in the ingest step.

## Step 13: Error handling
- What: Catch openai.APIError and ValueError instead of Exception.
- Why: Only expected errors are caught; real bugs stay visible (ruff BLE001).
- Alternative: except Exception with # noqa.
- Learned: Catch only the errors you expect; a blind except hides real bugs.

## Step 14: Skill gap tool
- What: compute_skill_gap returns a Pydantic model (have, missing); case-insensitive.
- Why: Structured output (Sprint 1 review lesson); "Python " and "python" count as the same.
- Alternative: plain dict; three categories incl. "optional" (JobSet has no essential/optional label).
- Learned: Learned: Keep the tool simple and deterministic (plain Python, no LLM); the caller decides which skills are required or optional.

## Step 15: Occupation requirements
- What: Find the occupation by majority vote over the top 20 job_postings hits; skill share >= 30% -> required, else optional.
- Why: ISCO has no "AI Engineer"; job ad texts contain words like "machine learning", the occupation skill lists do not.
- Alternative: search the occupations collection directly ("AI Engineer" -> Web technicians, wrong).
- Learned: Test retrieval with real queries; the first approach looked fine but gave a wrong match.

## Step 16: CV skill extraction
- What: extract_skills with gpt-5-mini via OpenRouter, structured output (Pydantic), system prompt in prompts.py.
- Why: Structured output and clean system/user roles (Sprint 1 review lessons); CV treated as data, not instructions.
- Alternative: keyword matching (misses synonyms), free-text answer (hard to parse).
- Learned: A prompt injection line in the CV was ignored; input validation limits CV length.

## Step 17: ESCO skill mapping
- What: map_to_esco searches the skills collection (k=1); distance <= 0.8 -> ESCO skill, else keep the CV skill (matched=False).
- Why: Chroma always returns a hit; without a threshold, "FastAPI" became "Swift".
- Alternative: no threshold (wrong matches), LLM-based mapping (slower, more cost).
- Learned: Exact matches have distance 0.0; unknown skills land above 1.0 -> a threshold separates them.

## Step 18: Job search tool
- What: search_job_postings with optional esco_label filter; keep only the best chunk per ad.
- Why: One ad can have several chunks; duplicates would waste result slots.
- Alternative: return all chunks.
- Learned: Chunking needs deduplication at search time.

## Step 19: Query translation
- What: One LLM call detects the language, translates to English and writes 3 search variants (multi-query); results merged, best score per chunk.
- Why: Required by the task (query translation) and enables multi-language support (H4) with one English KB.
- Alternative: HyDE, translation only (no multi-query).
- Learned: Multi-query finds results that a single query misses; detection + translation + variants fit in one structured call.

## Step 20: Agent with tool calling
- What: LangChain v1 create_agent with 6 tools (5 domain tools + search_knowledge), system prompt with workflow and answer language.
- Why: The LLM chooses the tools itself; the UI can show every tool call and its result.
- Alternative: fixed pipeline without LLM tool choice (no real tool calling).
- Learned: The agent called all tools in the planned order; limitation: ESCO names differ ("SQL" vs "use query languages").

## Step 21: Skill coverage check (problem fix)
- Problem: The agent listed "SQL" as missing, because the role requires "use query languages" (different ESCO name).
- What: check_skill_coverage (LLM, structured output) runs before compute_skill_gap and marks required skills covered by the user's skills.
- Why: Name matching cannot see that SQL covers "use query languages"; compute_skill_gap stays plain Python.
- Alternative: embedding similarity with a threshold (hard to tune), mention it only in the review.
- Learned: Test the full chain end-to-end; each tool was correct alone, but the chain gave a wrong gap.

## Step 22: Chat speed and progress
- What: Stream agent steps live in st.status; reasoning effort "low" for gpt-5-mini; short chat answers (max ~250 words).
- Why: One answer took 90 s without feedback and looked frozen; now 43 s with visible steps (core: progress indicators).
- Alternative: faster model (less reliable tool calling), only a spinner (no insight into steps).
- Learned: Measure with `time`; perceived speed depends on feedback, not only on real speed.

## Step 23: Analysis page and speed
- What: Skill gap & plan page with metrics, occupation vote chart, tables and learning plan cards (no invented URLs);
  batch embeddings in map_to_esco, coverage check on required skills only, st.cache_data, duration per step;
  watchdog + runOnSave for auto reload.
- Why: First run ~20 s (two LLM calls take ~16 s); same profile again is instant.
- Alternative: run the analysis through the chat agent (slower, less structured).
- Learned: Measure each step before optimizing; LLM calls dominate, not the vector search.

## Step 24: Knowledge base page and language test
- What: Knowledge base page (dataset info, counts, occupations, search with visible RAG steps);
  multi_query_search keeps the best chunk per ad; language_check.py writes docs/language-tests.md.
- Why: Shows the RAG process (E2); a repeatable test proves multi-language support (H4).
- Alternative: write the language test by hand from screenshots.
- Learned: Same question in 5 languages -> same top occupation (5/5 passed).

## Step 25: Security layers
- What: guard.py checks chat and search input (empty, max 2,000 chars, injection patterns) before any LLM call;
  system prompt rules as second layer; privacy note on the profile page; security_check.py writes docs/security-tests.md.
- Why: Core requirement (security for the domain, input validation) and M3 (prompt injection); a CV contains personal data.
- Alternative: rely on the system prompt only (one layer, no proof).
- Learned: Defense in depth: a regex guard is cheap and blocks obvious attacks, the prompt handles the rest (7/7 passed).

## Step 26: Unit tests
- What: pytest for compute_skill_gap and guard (26 tests, no API calls).
- Why: Edge cases are an evaluation criterion; tests run in seconds and cost nothing.
- Alternative: only manual tests in the app.
- Learned: Pure functions without API calls are the easiest to test.

## Step 27: History and export (E1, M7)
- What: export.py: chat as JSON/Markdown, learning plan as PDF (fpdf2)/CSV/JSON; download buttons in chat sidebar and plan page; 5 tests.
- Why: Users keep their plan and conversation; covers Easy 1 and Medium 7.
- Alternative: copy-paste from the UI.
- Learned: Export functions are pure functions -> easy to test without the UI.

## Step 28: Token usage, cost and logging (M5, M10)
- What: UsageTracker (LangChain callback) per session: tokens and cost per answer and per session in the UI;
  rotating log file logs/nextrole.log (step, model, tokens, cost, duration, errors); prices in config.py.
- Why: Cost transparency and debugging; one analysis costs about $0.01–0.02.
- Alternative: LangSmith tracing (external service, extra account).
- Learned: Input tokens grow with every chat turn; embedding calls are not tracked by LLM callbacks.

## Step 29: Help, multi-model, limits (E4, M1, M9)
- What: Help page (first page) + example question buttons; model choice GPT-5 mini / Claude Haiku 5.5 / Gemini 3.8 Flash
  via OpenRouter; rate limit 5 requests/min and USD 0.50 budget per session; optional own API key (session only, never logged);
  runtime.py passes model and key into tool threads.
- Why: Covers Easy 4, Medium 1 and Medium 9; protects the OpenRouter budget.
- Alternative: model in config only (no choice in the UI); limits only in the provider dashboard.
- Learned: Agent tools run in separate threads and cannot see st.session_state -> context variables are needed.
  The embedding model must stay fixed, because the vector DB was built with it.

## Step 30: RAG evaluation and A/B test (H7, H2)
- What: rag_eval.py with 8 test questions (reference = top required skills from the CSV); hit rate + RAGAs
  (context precision, context recall, faithfulness, answer relevancy) for A = full ads vs B = chunks 1000/200.
  Results: A precision 0.94 / recall 0.75, B 0.70 / 0.49. Agent and plan use A; knowledge base search keeps B with A/B view.
  Learning plan limited to 6 steps, evidence first.
- Why: Covers Hard 7 and Hard 2; decision based on measurements instead of guessing.
- Alternative: keep chunks everywhere (worse precision and recall), only manual testing.
- Learned: Whole job ads keep all required skills together; with only 8 questions, a hit-rate difference of 1 question is not meaningful.

## Step 31: Hybrid search (H1)
- What: rag/hybrid.py: BM25 (rank-bm25) + vector search merged with Reciprocal Rank Fusion (own rrf_merge, tested);
  strategy C in rag_eval.py.
- Why: Covers Hard 1; keywords like "SAP R3" or "PHP" need exact matching.
- Result: C precision 0.86 / recall 0.50 vs A 0.94 / 0.75 -> analysis and plan use vector search;
  chat tool search_knowledge and the knowledge base page use hybrid (keyword queries like "SAP R3").
- Alternative: LangChain EnsembleRetriever (moved packages in v1, version risk).
- Learned: Hybrid helps keyword queries, not natural-language questions; the test set decides, not the trend.

## Step 32: Own MCP server (H6, Oleg challenge 4)
- What: mcp_server.py (official MCP SDK, FastMCP, stdio) exposes search_job_postings, get_occupation_requirements,
  map_to_esco, compute_skill_gap (with coverage check). Demo: Claude Code as a second MCP client (docs/mcp.md).
  Renamed SkillMatch.score -> distance.
- Why: Covers Hard 6 and Oleg challenge 4; the testing client found two real issues (no coverage check, misleading field name).
- Alternative: expose tools via a REST API (FastAPI) instead of MCP.
- Learned: stdout is the MCP channel -> logging must go to file/stderr; an external client is a good reviewer.

## Step 33: Remote MCP workflow (M8, Oleg challenge 3)
- What: integrations/context7.py with the official MCP client (streamable HTTP) to https://mcp.context7.com/mcp.
  Workflow on the plan page: skill -> LLM maps it to a library or "none" -> up to 3 Context7 candidates ->
  user picks one and edits the link text -> "Add to plan" (idempotent) -> resource in plan and PDF/CSV/JSON export.
  Timeouts and errors are shown; the plan stays unchanged.
- Why: Covers Medium 8 and Oleg challenge 3 (a complete task, not only listing tools); learning plans get real documentation links.
- Alternative: let the LLM suggest links (risk of invented URLs).
- Learned: The first version returned "C2PA Specifications" for "analyse software specifications" ->
  Context7 only fits library/framework skills, so a relevance check is needed before the call.

## Step 34: Live job updates and schedule (M2, H3, Oleg challenge 7)
- What: pipeline/live_update.py fetches IT ads from the free Arbeitnow API into live_postings (upsert by slug,
  occupation by majority vote, content hash); pipeline/scheduler.py worker with data/schedule.json + run history and digest;
  page "Live updates": update now, schedule on/pause/cancel, history, digest, attribution; live ads with links in chat sources.
  JobSet stays the main knowledge base.
- Why: Covers Medium 2, Hard 3 and Oleg challenge 7 with real data; evaluations stay reproducible.
- Alternative: simulated updates from a held-back part of JobSet (not real-time).
- Learned: Arbeitnow appends a rotating promo line, so every ad looked "updated" (43, then 63) -> hash over normalized
  title, company, location and description without the promo line; second run: updated = 0.

## Step 35: Accounts and memory (M4, Oleg challenge 8)
- What: users.py with SQLite (data/users.db): register/login with bcrypt hashes, per-user memories (language, answer_length,
  target_role, note); agent tool remember_preference (only on explicit request); page "My memory" to view, edit, delete, delete all;
  CV stored only with opt-in; profile loaded after login; logout clears the whole session; "Signed in as" on every page;
  "Applied preferences" under each answer. Guest mode without memory.
- Why: Covers Medium 4 and Oleg challenge 8; personal data stays under the user's control.
- Alternative: Google login via OIDC (external setup), PostgreSQL (needs a server).
- Learned: "short" was ignored because the base prompt also had a fixed length -> one rule only, preferences at the end of the prompt;
  showing the applied preferences made the problem visible.

## Step 36: Analytics dashboard (H5)
- What: structured events in logs/events.jsonl (metadata only, user as hash); pure aggregation module analytics.py;
  page "Analytics" with filters, KPIs, cost/calls per day, latency per step, tool usage, languages, occupations,
  guard/rate-limit blocks, live updates and RAG quality (A/B/C).
- Why: Covers Hard 5; shows cost, speed, safety and quality in one place.
- Alternative: LangSmith or Grafana (external services).
- Learned: Area charts with one day of data look like a solid block, and stacked bars add up different kinds of latency.
  Finding: some JobSet ads start with "Here is a rewritten job description..." (generation leftover) -> documented as a limitation.

## Step 37: Recovery from failure (Oleg challenge 11)
- What: resilience.py wraps every tool (timeout 30 s, structured error result) and every LLM call (1 retry with backoff,
  then fallback model anthropic/claude-haiku-5.5); chat shows "Incomplete: <tool> failed" + Retry; plan page keeps finished
  steps and retries only from the failed step; dev-only failure simulator (NEXTROLE_DEV=1); failure_check.py -> docs/failure-tests.md (7/7).
- Why: Oleg challenge 11; the user's work is never lost and unfinished results are never shown as complete.
- Alternative: show a generic error and let the user start again.
- Learned: Returning tool errors as structured results lets the agent explain what is missing instead of crashing.

## Step 38: Oleg challenge 5 (part A) – focus the learning plan on selected skills

**What:** The "Missing" table on the Skill gap & plan page is selectable
(st.dataframe, on_select, multi-row). "Update plan for selected skills"
creates a learning plan only for the selected skills; "Reset to full plan"
returns to the full plan. The plan_cache key includes the sorted selected
skills, so the same selection never triggers a second LLM call.
After the LLM call, Python keeps only steps whose skill matches a selected
skill and warns about selected skills without a step. Max. 6 steps; a
caption explains this when more are selected. `altair` added to
pyproject.toml (it was imported but only installed via Streamlit).

**Why:** Oleg challenge 5 asks for tool results the user can click to
refine the result. The filter in code is needed because the prompt alone
did not stop the LLM from adding extra skills.

**Alternative:** Only a prompt instruction (not reliable, see Learned);
a chat command instead of a table selection (less discoverable).

**Learned:** The first version returned 4 steps for 2 selected skills and
French translations in skill names. A deterministic filter after the LLM
call fixed both. Steps without a supporting ad are shown honestly
("no evidence in the retrieved ads") instead of inventing a source.
CV skill extraction is not fully deterministic between two analyses.

## Step 39: Clean ruff check for the whole repo

**What:** Fixed the 20 remaining ruff errors in older files (type
parameters, ClassVar/frozenset, ContextVar default None, loop variable
binding in a test lambda, small style fixes). The broad `except Exception`
blocks stay and are marked with `# noqa: BLE001` plus the reason.

**Why:** `uvx ruff check .` should pass for the whole repo before the review.

**Alternative:** Narrow every broad except to specific exception types
(risk: an unexpected error would crash the app again).

**Learned:** Broad excepts are intentional for resilience (Oleg 11: the
app must never crash); a documented noqa makes that decision visible.
B023 showed a test lambda that could silently use the wrong loop value.

## Step 40: Structured learning plan output

**What:** PlanStep has a new field `deliverables: list[str]`; `action` is
one short sentence. The plan page shows an overview table (Skill | Weeks |
Evidence) and each step with Why, Action, Deliverables as a bullet list and
Evidence. Exports (PDF, CSV, JSON) include deliverables; old cached plans
default to an empty list. A caption shows "covers N of M missing skills"
and names the skills that were not planned (max. 6 steps).

**Why:** Core requirement "structured responses" (lesson from Sprint 1
review: LLM output must be clearly structured, not long free text).

**Alternative:** Parse "(1) ... (2) ..." from the action text with regex
(fragile); show all missing skills without a step limit (plan too long).

**Learned:** Structure belongs in the Pydantic schema, not in prompt
wording. The LLM repeated "no evidence" in Why although the Evidence field
already shows it; the prompt now keeps Why about the role only.

## Step 41: Oleg challenge 5 (part B) – click a chart bar to compare occupations

**What:** The occupation votes chart has an Altair point selection
(st.altair_chart with on_select="rerun"). Clicking a bar computes the skill
gap against that occupation with the existing occupation and skill gap logic
(no LLM call), shown as "Compared with: <occupation> (selected)" in the same
metrics and tables. "Back to matched occupation" restores the original gap.
Results are cached per occupation; a new analysis clears selection and cache.
The learning plan only changes when the user clicks "Update plan".

**Why:** Oleg challenge 5 asks for interactive tool results the user can
click to refine; part A covered tables, part B covers charts.

**Alternative:** A selectbox with occupations (less direct); regenerate the
plan on every click (one LLM call per click, slow and costly).

**Learned:** The chart selection arrives as a plain dict in Streamlit's
AppTest; attribute access (event.selection) crashed 7 tests, dict access
(.get("selection", {})) works in the app and in tests.

## Step 42: Oleg challenge 10 (part A) – preview & approve a GitHub issue

**What:** A learning plan step can become a GitHub issue in a private repo
(junesdream/nextrole-learning-plan). Flow: "Create GitHub issue" -> preview
(no API call) -> user edits title and body -> "Confirm & create" -> issue
link, then "Open issue". New module integrations/github_issues.py with
the GitHub REST API, wrapped in resilience.call_tool (timeout, structured
errors, clear messages for 401/403/404/422/rate limit). Fine-grained token
with Issues read/write for this one repo only (GITHUB_TOKEN, GITHUB_REPO in
.env). Without token the button is disabled and the rest of the app works.

**Why:** Oleg challenge 10: a tool changes a real external system, with
preview, correction, confirmation and no duplicates.

**Alternative:** Own SQLite application tracker (only internal, a reviewer
could say "not an external system"); Google Calendar/Notion via MCP (more
auth work).

**Learned:** No duplicates needs an idempotency key: user + target role +
skill, stored as a hidden marker in the issue body and checked before every
create. The first key depended on plan content, so a regenerated plan would
have created a duplicate; after the fix a new analysis showed "Already
exists: #3". A double-click guard in session_state covers the same session.

## Step 43: Oleg challenge 10 (part B) – chat agent proposes, user confirms

**What:** New agent tool propose_github_issue(skill) only drafts an issue
(title, body from the matching plan step or a short draft) and makes no
HTTP call. The chat shows a preview form under the answer; "Confirm &
create" calls the same create_issue as the plan page, with the same
idempotency key (user + target role + skill). The agent has no tool that
creates issues. Without GITHUB_TOKEN the draft works, confirm is disabled.

**Why:** Oleg challenge 10 says a *tool* changes an external system; the
agent may prepare the change, but only the user's click executes it
(human-in-the-loop).

**Alternative:** Give the agent a create tool and ask for confirmation in
text ("yes" in chat) – an LLM could call it without a real confirmation.

**Learned:** One shared create path keeps the duplicate protection
consistent: asking the chat for "java" returned "Already exists: #3",
the issue created on the plan page. A new skill with an edited title
created #5.

## Step 44: Fixes from the full app test (part A: UI and texts)

**What:** Help page describes all pages in sidebar order (incl. login,
focused plan, click-to-compare chart, Context7, GitHub issues); sidebar
order matches Help; privacy text mentions "Remember my CV"; Profile CV
status updates right after saving; "Match score" renamed to "Occupation
match" with "N of M search hits" tooltip (page and PDF); Context7 snippet
cleaned of markdown escapes; Context7 panel closes after "Add to plan";
latency chart axis in seconds.

**Why:** A full test as a new user ("reviewer") showed outdated or
misleading texts; "Match score" looked like skill coverage but measures
how sure the occupation match is.

**Alternative:** Leave texts and explain in the README only (users read
the app, not the README).

**Learned:** Testing the app as a new user finds problems the unit tests
cannot see: outdated help, misleading labels, raw markdown.

## Step 45: Fixes from the full app test (part B: plan, evidence, sources, chat)

**What:** The full learning plan uses the same Python validation as the
focused plan: every step gets the exact ESCO label (no "Java (java)"),
steps for skills that are not missing are dropped. An ad_id stays as
evidence only if the ad text contains the skill. Live ads above
LIVE_MAX_DISTANCE (config.py, 1.0) are dropped, HTML is stripped from
their snippets. The chat prompt bases learning advice on the skill gap and
cites sources. README findings extended (ESCO marketing skills, JobSet
placeholders, digest without seniority, scheduler worker).

**Why:** The full app test showed duplicated skill names (also in PDF and
GitHub issue titles), the same 5 ads as evidence for every step,
unrelated live ads with raw HTML, and chat advice not based on the gap.

**Alternative:** Fix only the prompts (not reliable); hide evidence
entirely (less transparent).

**Learned:** Validate LLM output in code, not only in the prompt.
Honest "no supporting ad" is better than evidence that does not support
the step.

## Step 46: Clean-up after self-review

**What:** Removed the uv scaffolding (placeholder description in pyproject.toml, "Hello from nextrole!" entry point), made data_prep.py use config.DATA_PROCESSED, and corrected the knowledge-base default in docs/rag-evaluation.md.
**Why:** A reviewer-style analysis of the repo found these leftovers. They make the project look unfinished, and the relative path broke the ingest when the script ran from another folder.
**Alternative:** Leave them as they are. Rejected, because they are small and easy to fix.
**Learned:** A self-review with fresh eyes finds problems that daily work hides.

## Step 47: Fixes from the self-review (guard, sources, target role)

**What:** Narrowed the "act as" guard pattern to real role-change injections, showed the correct score label per source (distance for vector search, relevance score for hybrid search), and validated the guest target role with a length limit and the guard. Added tests for all three.
**Why:** The guard blocked normal questions like "How do I act as a team lead?", the Sources box called hybrid scores "distance" although higher means better, and the guest target role went into prompts without any check.
**Alternative:** Remove the "act as" pattern completely. Rejected, because role-change injections are a real risk.
**Learned:** Security rules need tests for false positives too, not only for attacks.

## Step 48: Visible tool calling in the chat

**What:** The chat shows a live status box while the agent works ("✓ extract_skills done", ...). Under the answer, each tool call has one readable summary line (for example "→ 11 missing skills, 7 skills you already have") above the raw Args/Result JSON. Added unit tests for summarize_tool_result.
**Why:** In the pre-review, JTL could not see the tool calling process in the app. Before, it was only visible as collapsed JSON.
**Alternative:** Only explain the JSON in the demo. Rejected, because the process should be visible without opening the code.
**Learned:** A feature is only useful in a review if the reviewer can see it in the app.

## Step 49: Unit tests for the RAG core

**What:** Added tests/test_rag_core.py with 22 tests for retriever.search, plan_query and multi_query_search, hybrid_search, the occupation vote and map_to_esco. They use fakes, so they need no API key and no Chroma database.
**Why:** The self-review showed that the RAG core, the main topic of Sprint 2, had almost no unit tests. Its quality was only shown by reports from scripts run by hand.
**Alternative:** Rely on the RAGAs evaluation only. Rejected, because it checks answer quality, not whether each function works correctly.
**Learned:** Evaluation and unit tests check different things; a RAG app needs both.

## Step 50: Readable previews

**What:** Previews on the knowledge-base page and in the chat sources now end at a whole word with "…", with a "Show full text" expander where the full text is available. The shared function shorten_preview lives in src/nextrole/text_utils.py, so tools and UI can both use it; job_search.py uses it too.
**Why:** Previews were cut in the middle of a word without any sign, which looked like a bug.
**Alternative:** Put the function in ui/. Rejected, because tools must not import from the UI layer.
**Learned:** Shared helpers belong in a neutral module, not in one of the layers that use them.

## Step 51: Context7 UX fixes

**What:** The Context7 options show the library title without a URL; when several libraries have the same title, the library id is shown as inline code so they can be told apart (library_labels in integrations/context7.py). The snippet ends at a whole word with "…", and "Add to plan" shows a message that the link was added to Resources.
**Why:** While testing the app as a user, the URLs in the options looked like links but only selected the option. After removing them, libraries with the same title had identical labels, and Streamlit stores a radio choice by its label, so every click selected the same library.
**Alternative:** Keep the URLs in the labels. Rejected, because they look clickable but are not.
**Learned:** Testing the app as a normal user finds problems that unit tests cannot see, and a UI fix can create a new bug.

## Step 52: Compare CV with a specific job ad (chat)

**What:** A new agent tool `compare_with_job_ad` compares the CV with one job ad that the user pastes into the chat or attaches as PDF/TXT. Only the chat has this feature; the Skill gap & plan page is unchanged.
- **Input:** an attached file becomes "<question>\n\nJob ad (from <file>):\n<text>"; without a question a default question is used. The chat shows the question and the ad in a "Job ad (<file>)" expander. The PDF text is read with the same `read_pdf` as the CV upload (moved to `ui/file_text.py`). The chat message limit is the job ad limit (`MAX_AD_CHARS`, 10,000 chars); the guard still checks every message.
- **Tool gating:** if the user's message contains a job ad (`is_job_ad_message`: a "Job ad (from ...):" line or more than `JOB_AD_MIN_CHARS` = 1,500 chars), the agent is built for this turn with only `extract_skills`, `map_to_esco` and `compare_with_job_ad`. Other turns get all tools.
- **Extraction first, ESCO only for matching:** an LLM extracts the ad's skills freely from the tasks and requirements (structured output, English names, one skill per item, must-have unless the ad marks it optional, e.g. "idealerweise"). ESCO labels are used only internally to match against the user's skills; skills without an ESCO match are kept. The result lists show the original ad skill names, and `ad_skills` lists every extracted skill with its ESCO name.
- **Strict coverage only here:** after the name match, a separate strict coverage prompt counts only the same skill, a direct synonym or an abbreviation ("CI/CD" = "continuous integration"), not related tools (React does not imply REST). The Skill gap & plan page keeps the normal coverage check.
- **Robustness:** `user_skills` accepts None and empty values and drops them. A LangChain error string as tool result ("Error invoking tool ...") is shown with `st.error`, shortened to about 300 chars with a "Show full error" expander, instead of breaking `st.json`.

**Why:** Users find real job ads and want to know what is missing for that ad, not only for an ESCO occupation. Prompt rules alone did not stop the agent from running the target-role flow first, because the first chat message always starts with the target role and CV.

**Alternative:** Only a prompt rule for job ads. Rejected, because the agent still called `get_occupation_requirements`, `compute_skill_gap` and `search_job_postings` before the job ad tool. Mapping the ad to ESCO labels and showing them was rejected too: labels like "design questionnaires" for "test design" confused users.

**Bug found:** for the GWAdriga ad, the extraction returned `required: []` (only 3 nice-to-have skills), also with the full text and the updated prompt. A Pydantic field named `required` collides with the JSON Schema keyword of the same name; in a direct A/B test with the same prompt, the field stayed empty twice, while a field named `must_have` got about 20 skills twice. The field was renamed to `must_have`, and a unit test makes sure no field is named `required` again.

**Learned:** When structured output is wrong, look at the raw LLM output and test one change at a time before changing the prompt again. Field names in a schema are part of the prompt, and names that are JSON Schema keywords can break it.

## Step 53: Untangle module dependencies, split the plan page

**What:** Refactoring only, no logic changed.
- `get_llm` and `invoke_structured` moved from `tools/cv_skills.py` to the new `src/nextrole/llm.py`. Agent, RAG, integrations and the other tools import them from there.
- `parse_skills` (from `pipeline/ingest.py`) and `strip_html` (from `pipeline/live_update.py`) moved to `text_utils.py`. Tools no longer import from the pipeline scripts.
- `ui/plan.py` was split: the Context7 part (`step_resources`) is now in `ui/plan_context7.py`, the GitHub issue part (preview, confirm, pending guard) in `ui/plan_github.py`. `plan.py` keeps the page and calls both.
- Tests that patched `cv_skills.get_llm` now patch `llm.get_llm`; the same change in `evaluation/failure_check.py`. `test_live_update.py` imports `strip_html` from `text_utils`.

**Why:** Reviewer feedback: "untangle module dependencies, split the plan page". Eight modules imported an LLM helper from the skill-extraction tool, and tools imported helpers from pipeline scripts that are meant to be run from the command line. `plan.py` had grown to about 700 lines with three unrelated features.

**Alternative:** Leave the helpers where they were and only add re-exports. Rejected, because the dependency direction stays wrong and the old paths keep working by accident. Splitting the plan page into several Streamlit pages was rejected too: it is one page for the user, only the code is split.

**Learned:** Helpers should live in a neutral module as soon as a second layer uses them (the same lesson as Step 50). A mock must patch the module where the name is looked up, so moving a function also moves the patch target in the tests.

## Step 54: Monorepo with backend/ and frontend/, FastAPI replaces Streamlit step by step

**What:** The repo is now a monorepo. The Python project (`pyproject.toml`, `uv.lock`, `.python-version`, `.env.example`, `src/`, `tests/`, `.streamlit/` and the local `data/` and `logs/`) moved into `backend/` with `git mv`; `README.md`, `docs/` and `.gitignore` stay at the root.
- **Paths:** `config.PROJECT_ROOT` is now `backend/`, so `data/` and `logs/` need no change. New `config.REPO_ROOT` and `config.DOCS_DIR` point to the shared `docs/` folder; analytics and the four evaluation scripts use `DOCS_DIR`. The `.gitignore` entries start with `backend/`. `pyproject.toml` reads `../README.md`, because the build fails without a readme file in `backend/`. All commands run from `backend/`; README and `docs/mcp.md` say so.
- **FastAPI:** `fastapi` and `uvicorn` are dependencies. `nextrole/api/main.py` has the app, `GET /health` (`{"status": "ok"}`) and CORS for `http://localhost:3000`. Start it with `uv run uvicorn nextrole.api.main:app --reload` in `backend/`.
- Streamlit keeps working next to it: `uv run streamlit run src/nextrole/app.py` from `backend/`. The frontend folder is not created yet.

**Why:** The Streamlit pages mix UI and logic, so the app cannot get a normal web frontend. A separate Next.js frontend needs an HTTP API. Both live in one repo, so API and frontend change together and share `docs/`.

**Alternative:** A second repository for the frontend, or a rewrite of the whole UI at once. Rejected, because two repos make a change that touches API and UI slow to review, and a big-bang rewrite leaves no working app in between. Instead each page moves to an endpoint and a Next.js page one at a time, and Streamlit is removed when the last page is moved.

**Learned:** Moving a project folder breaks more than imports: anything that walks up from `__file__`, shared folders such as `docs/`, build metadata such as the readme path and the `.gitignore` patterns all assume the old root. A folder move needs a search for every path, not only a `git mv`.

## Step 55: API login with a server-side session cookie

**What:**
- New `nextrole/sessions.py` with a `sessions` table in `users.db`: create, get user by token, delete. The token comes from `secrets.token_urlsafe(32)`, only its SHA-256 hash is stored, and it expires after `config.SESSION_DAYS` (7) days.
- New `nextrole/api/auth.py`: `POST /auth/register`, `POST /auth/login`, `POST /auth/logout`, `GET /auth/me` and the dependency `get_current_user`. Accounts and passwords stay in `users.py`.
- The cookie is HttpOnly, SameSite=Lax, Path=/. `Secure` is on with `NEXTROLE_COOKIE_SECURE=1` (off for localhost). CORS allows credentials for the frontend origin.
- Login and register share a limit of `RATE_LIMIT_PER_MINUTE` attempts per client IP (429). A 422 response of `/auth` does not repeat the request body, so the password is never returned.

**Why:** Streamlit keeps the login in its own server session. A separate frontend needs the API to know the user on every request. With HttpOnly, JavaScript cannot read the token, and a server-side session can be ended at logout.

**Alternative:** A signed JWT. Rejected, because it stays valid until it expires unless the server keeps a block list, and then the server has state anyway. Keeping the token in `localStorage` was rejected, because any injected script could read it.

**Learned:** Framework defaults can leak secrets: FastAPI's validation error echoes the input. `bcrypt` 5 raises `ValueError` for passwords over 72 bytes, so login must handle it. The rate limit lives in memory: it is per process, resets on restart, and behind a reverse proxy all users share the proxy's IP unless the forwarded address is configured.

## Step 56: Rate limit and daily LLM budget per user on the server

**What:**
- New `nextrole/user_limits.py` with the tables `request_times` and `daily_usage` in `users.db`. A request is checked and recorded in one `BEGIN IMMEDIATE` transaction, so parallel requests cannot pass the limit. Timestamps older than 60 s are deleted.
- Each user has `RATE_LIMIT_PER_MINUTE` requests per minute and `USER_DAILY_BUDGET_USD` (0.50) per UTC day. `UserUsageTracker`, a subclass of `UsageTracker`, saves cost and tokens after every LLM call, also when a later step of the request fails.
- New `nextrole/api/limits.py`: the dependency `limit_user` for LLM endpoints (401 without login, 429 with `Retry-After`) and `GET /usage`, which does not count as a request.
- Streamlit keeps its limits per browser session (`SESSION_BUDGET_USD`).

**Why:** Limits in the browser session are reset by a new session or browser. The API uses the server's OpenRouter key, so the server has to enforce them per account.

**Alternative:** Counters in memory, like the login limit of Step 55. Rejected, because a restart resets them and each process counts on its own. Reserving an estimated cost before a request was rejected too: the estimate would be rough and needs a correction after every call.

**Learned:** The cost of a call is only known afterwards, so running requests can slightly exceed the budget; the next request is then blocked. Context variables set in a sync FastAPI dependency do not reach the endpoint, so `limit_user` is async. Embedding calls do not trigger LangChain callbacks, so their (small) cost is not counted. Anyone can register a new account with a fresh budget, so this limits one account, not the total cost.

## Step 57: Login in the Next.js frontend with the existing session cookie

**What:**
- `frontend/src/lib/api.ts`: a small typed `fetch` client. It sends every request with `credentials: "include"`, turns the API's `detail` (text, or the list of a 422) into one readable message, and reports an unreachable server. The base URL is `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`, see `frontend/.env.local.example`).
- `/login`: log in and register (with repeat password). `/`: checks `GET /auth/me`, redirects to `/login` on 401, shows the username, today's usage from `GET /usage` and a logout button.
- The backend is unchanged.

**Why:** First page of the move from Streamlit to Next.js (Step 54). Every later page needs a logged-in user and the same way to call the API.

**Alternative:** An auth library such as Auth.js, or a data library such as SWR. Rejected, because the session already lives in the backend and two pages do not need a cache. A redirect on the Next.js server (`proxy.ts` or a server component) was rejected too: it would only work while the cookie also reaches the frontend host, and the API has to check the session anyway.

**Learned:** With `cacheComponents`, Next.js hides a left page with React `<Activity>` instead of unmounting it, so its state survives. The pages clear passwords and user data when they are hidden, and logout does a full page load. The frontend must be opened as `http://localhost:3000`: CORS allows only this origin, and with `127.0.0.1` on one side the `SameSite=Lax` cookie is not sent.

## Step 58: One website design for the Next.js frontend

**What:**
- The root layout has a header (logo, language menu, light/dark toggle, login state) and a footer on every page. Dark is the default theme (`next-themes`).
- `AuthProvider` holds the login state for the header and the pages and checks `GET /auth/me` again on every page change.
- Logged out, `/` and `/login` show the same start page: pitch, three steps and the login/register card (`/login?mode=register` opens registration). `/` no longer redirects to `/login`. Logged in, `/` shows the dashboard.
- A small canvas draws a faint letter rain behind the start page, off for `prefers-reduced-motion`.
- The language choice is stored in `localStorage`. Nothing reads it for AI answers yet, and the UI stays English.
- Fixed the font variable in `globals.css`: `--font-sans` pointed to itself, so Geist was not used.

**Why:** Every later page needs the same frame and the same login state.

**Alternative:** Each page renders its own header and asks the API itself (duplicate requests, and header and page can disagree). Server-side login check: rejected for the reason in Step 57.

**Learned:** `useSearchParams` needs a `Suspense` boundary when pages are prerendered. Pages kept alive by `<Activity>` stay in the DOM, so form fields use `useId`.

## Step 59: Profile in the API and Next.js

**What:**
- New `nextrole/api/profile.py`: `GET /profile`, `PUT /profile`, `POST /profile/pdf` (PDF to text) and `POST /profile/extract`. Only the extraction calls the LLM; it uses `limit_user`, so it is rate limited and its cost is recorded for the user.
- New `nextrole/profiles.py`: the input checks of the Streamlit Profile page (target role length and guard, CV not empty and at most 20,000 chars). Role and CV are the same memory items as in Streamlit; the CV is stored only with the opt-in.
- New: an editable skill list in the table `profile_skills`. Each skill passes the guard, at most 100 skills. "Delete all my data" removes it too.
- Frontend: page `/profile`, and three step cards on the start page after login.

**Why:** Profile is the first step of the path; skill gap and learning plan need it.

**Alternative:** A multipart upload (needs the extra dependency `python-multipart`), so the PDF is sent as the request body instead. Skills as a new memory key was rejected, because it would also show up in the Streamlit memory page and the chat preferences.

**Learned:** Streamlit kept the profile in the browser session. Without it, a CV that is not stored is gone after leaving the page, and saving again needs the CV again.

## Step 60: Skill gap in the API and Next.js

**What:**
- New `nextrole/api/skill_gap.py`: `POST /skill-gap` compares the saved skills with the target role and, if given, with one job ad. It uses `limit_user`, so it is rate limited and LLM cost is recorded.
- The role comparison is the Streamlit pipeline (`run_analysis_steps`), started with the saved skills instead of the CV extraction. The job ad comparison is `compare_with_job_ad` from the chat, with the same length check and input guard.
- Page `/skill-gap`: matched and missing skills, covered skills with reasons, the job ads as sources. The learning plan comes later.

**Why:** Second step of the path. The user's edited skill list should decide the result, not a new extraction from the CV.

**Alternative:** Extract the skills from the CV again. Rejected, because the CV is often not stored, it costs one more LLM call and it ignores the user's edits.

**Learned:** A pipeline that keeps the results of finished steps can also be started in the middle by filling in the first result.

## Step 61: Learning plan in the API and Next.js

**What:**
- New `nextrole/learning_plans.py`: one record per user in the table `learning_plans` holds what Streamlit keeps in the browser session (analysis, created plans, Context7 proposals, created GitHub issues). "Delete all my data" removes it.
- New `nextrole/api/learning_plan.py` (`GET` and `POST /learning-plan`, export as PDF, CSV, JSON) and `api/plan_steps.py` (Context7 resources and GitHub issue per step). The analysis, plan, export and integration code is the same as in Streamlit.
- Creating a plan and searching resources use `limit_user`. A saved plan is shown again without counting a request.
- Page `/learning-plan`: everything the Streamlit page shows. Card 3 on the start page links to it.

**Why:** Third and last step of the path.

**Alternative:** Keep the plan only in the browser and send it back for export and GitHub issues. Rejected, because the server would have to trust plan text and resource links from the client, and a reload would cost a new LLM call.

**Learned:** What Streamlit keeps in `st.session_state` needs an explicit home in a web API. Small functions inside a Streamlit page cannot be imported without running the page, so the coverage note is written a second time in `api/plan_view.py`.

## Step 62: Chat in the API and Next.js

**What:**
- New `nextrole/api/chat.py`: `GET`, `POST` and `DELETE /chat`, export as JSON or Markdown, `POST /chat/pdf` for a job ad PDF, and confirm or cancel of a GitHub issue draft. `POST /chat` checks the input (same guard and length limit as Streamlit) and then uses `limit_user`.
- New `nextrole/chat_history.py`: the history per user in the table `chat_messages`; every query filters by the user id. "Delete all my data" removes it.
- New `nextrole/chat_turn.py`: profile prefix, sources and issue context around the unchanged agent (`run_chat`).
- Privacy: the CV text in tool arguments is replaced before it is stored, and tool error details are not sent or stored. For API requests, log lines of failed LLM calls and chat tools contain the error type, not the message.
- Page `/chat`: messages, tool calls, sources, issue drafts, preferences, usage, retry, job ad upload, export. Model output is shown with a small Markdown renderer that builds React elements, so HTML stays text and no images are loaded.

**Why:** The chat is the main way to ask follow-up questions about the gap and about single job ads.

**Alternative:** Keep the history in the browser and send it with every message. Rejected, because the client could then invent earlier answers and tool results. Streaming the tool steps live was left out for now: the page shows "Thinking…" and then all tool calls. A Markdown library was not added.

**Differences to Streamlit:** The history stays after logout until it is cleared. A failed message is not stored; it stays in the input field. Without a stored CV the agent gets the saved skill list. There is no model choice, own API key or failure simulator.

**Learned:** Data that only lived in the browser session needs a new privacy check once it is stored on the server.

## Step 63: Help and My memory in the API and Next.js

**What:**
- New `nextrole/api/memory.py`: `GET /memory`, `PUT /memory/{key}`, `DELETE /memory/{id}` and `DELETE /memory`. It calls the same functions in `users.py` as the Streamlit page. The user comes from the session only; an item of another user answers 404, like an unknown one.
- "Delete all my data" answers 409 while a chat answer or learning plan of this user is being created.
- Page `/memory`: list, add or edit, delete one item (with a confirm step), delete all (with a checkbox).
- Page `/help`: public and static. The texts are adjusted where the web app differs (daily budget, saved chat and plan, no model or API key choice). Knowledge base, live updates and analytics are named as Streamlit only.
- Links: "Help" in the footer, "My memory" on the start page after login.

**Why:** Both pages are needed without Streamlit, and users must be able to delete the data the web app stores about them.

**Alternative:** A help endpoint that serves the texts and limits. Rejected, because the page is static. The limits are therefore written a second time in the page and must be changed with `config.py`.

**Learned:** Deleting while a request is still running can bring data back, so deletion uses the same per-user locks as the requests that write. The locks are per process.

## Step 64: Knowledge base, live updates and analytics in the API and Next.js

**What:**
- New `nextrole/api/knowledge.py` (`GET /knowledge`, `POST /knowledge/search`), `api/live_updates.py` (`GET /live-updates`, `PUT` and `DELETE /live-updates/schedule`, `POST /live-updates/run`) and `api/analytics.py` (`GET /analytics`). Search, scheduler and aggregation code is the same as in Streamlit.
- Access as in Streamlit: knowledge base and live update status are open to guests, the schedule can be changed by anyone, analytics needs a login. Without an OpenRouter key the first two answer 503.
- Pages `/knowledge-base`, `/live-updates`, `/analytics`, linked in the header. The charts are horizontal CSS bars with the colors of the Streamlit page.

**Why:** These were the last pages that existed only in Streamlit.

**Difference to Streamlit:** The search and "Update now" need a login, because the API's rate limit and daily budget are per account (Step 56). Only one manual update runs at a time.

**Alternative:** A separate limit for guests (per IP), so they can search as in Streamlit. Rejected, because every new guest would get a new budget on the server's key. A chart library was not added.

**Learned:** A guest can still turn on the shared schedule, and the worker then spends the server's key. This matches Streamlit, but should be restricted before the API is public. Embedding calls are not counted in the budget (Step 56), so a manual update is limited mainly by the rate limit.

## Step 65: Profile saving, session role and language in the web app

**What:**
- Saving the profile no longer needs the CV again: it needs a CV, a skill or a stored CV. With "Remember my CV" ticked and an empty CV field, the stored CV is kept.
- With "Remember my target role" off, the role is kept for the login session (table `session_roles`) and goes before a remembered role. Logout, a new login and "Delete all my data" remove it.
- The language menu follows the login: the saved preference after login and after saving it on My memory, English for logged-out visitors and users without a preference (`lib/language-rules.ts`).
- Header links to Profile, Skill gap, Learning plan, Chat and Help.
- First frontend tests, with Node's built-in runner (`npm test`), no new dependency.

**Why:** Gaps to Streamlit found after moving the pages.

**Alternative:** Keep the session role in the browser and send it with every request. Rejected, because every endpoint would have to accept and check it.

**Learned:** What Streamlit's session did by itself (keeping a value, forgetting it for the next user) has to be built on purpose, on the server and in `localStorage`.

## Step 66: Guest mode with example data, closed registration, start without API key

**What:**
- "Continue as guest" on the start page. Profile, Skill gap, Learning plan and Chat then show fixed, invented data (`frontend/src/lib/example-data.ts`), labelled "Example" and read-only. Guest mode is only a flag in the browser tab (`sessionStorage`): no account, no cookie, no request to these endpoints. A login ends it.
- `NEXTROLE_REGISTRATION_CLOSED=1` closes registration in the API (403) and in Streamlit. Default: open. Login is unchanged.
- Without `OPENROUTER_API_KEY` the API starts, and endpoints that call an LLM answer 503 with a clear message before the request is counted.
- Found on the way: the public live update status showed target roles that can come from a user's profile. Without a login it now has no roles, digests or error texts, and changing the schedule needs a login (this replaces the access rule of Step 64).

**Why:** Visitors can see what the app does without an account, without cost and without access to anyone's data. A public server needs a way to stop new accounts.

**Alternative:** A shared demo account or guest endpoints. Rejected, because a demo account stores data that every visitor shares, and guest endpoints add public code for data that never changes. Guest mode in Streamlit lets guests run the real analysis; that was not copied, because it costs money and needs a key.

**Learned:** "Public" endpoints need a second look once logged-in users write to shared files.

## Step 67: Model choice and own OpenRouter key in the web app

**What:**
- "AI settings" in the header (after login): the same models as Streamlit (`GET /models` reads `config.AVAILABLE_MODELS`) and an optional OpenRouter key. Embeddings keep `config.EMBEDDING_MODEL`, but use the same key.
- The key is kept in `sessionStorage` of the tab (`lib/ai-store.ts`). Logout, an expired session and a login of another user remove it.
- It is sent only with paid requests, as the header `X-OpenRouter-Key` (model: `X-NextRole-Model`): CV skill extraction, skill gap, learning plan, resource search, chat, knowledge search, manual live update. `api/ai_choice.py` checks both; `limit_user` puts them into the request context. An error never repeats the value.
- Provider error texts are cleaned with `runtime.redact` before they are logged or stored (tool errors, Context7 proposals, live update history).
- A learning plan is saved per model, so another model creates a new plan. The finished analysis is reused.
- Knowledge base and live update status now open without a server key (local reads only), so they work for users who bring their own.

**Why:** Both were available in Streamlit only.

**Alternative:** Store the key encrypted in the account. Rejected, because the server would then hold users' keys. A cookie was rejected too: it would be sent with every request, not only the paid ones.

**Differences to Streamlit:** The rate limit and daily budget also apply with an own key, and are counted per account. Scheduled live updates use the server's key only. Changing the model keeps the finished analysis.

**Learned:** Without a server key, even local reads failed, because opening a Chroma store already built the embedding client. It is now built at the first embedding call.

## Step 68: Live progress in the web app

**What:**
- Chat, skill gap, learning plan and "Update now" show their steps while they run, as Streamlit does with `st.status` and `st.progress`.
- The same POST endpoints send Server-Sent Events (`api/progress.py`) if the request has `Accept: text/event-stream`, else the JSON result as before. Events: `step`, `progress`, then `result` or `error`.
- Login, input checks, rate limit and budget run before the stream starts, so they stay HTTP errors. A later error is an `error` event with the same status and masked text.
- Events carry only step names, states and durations (live updates: the progress text), no tool arguments, results or error reasons.
- The work runs in its own thread with a copy of the request's context (model, own key, user). It finishes if the browser leaves, so the answer is saved and the cost counted.
- The browser reads the stream with `fetch` (`lib/sse.ts`), with no new dependency.

**Why:** A request can take up to a minute, and "Thinking…" did not say whether anything happened.

**Alternative:** `EventSource` cannot send a POST body or the key header. A job id with a second GET stream or polling would need stored jobs. WebSockets are two-way, which is not needed.

**Limits:** The answer text still arrives in one piece, as in Streamlit. A proxy that buffers responses would show all steps at the end.

## Step 69: Session usage and failure simulator in the web app

**What:**
- Under the header: "Usage this session: calls · tokens · cost" (`GET /usage/session`), updated after each paid request. A session is one login. The totals are stored in table `session_usage` and removed with the session.
- "Developer: simulate failure" under AI settings, with the failures and tools of the Streamlit sidebar. The choice is kept in the tab and sent as `X-NextRole-Failure` and `X-NextRole-Failure-Tool` with paid requests and GitHub issue creation.
- `api/simulator.py` is an app-wide dependency. Without `NEXTROLE_DEV=1` it ignores the headers and `GET /simulator` answers 404.

**Why:** Both existed in Streamlit only.

**Alternative:** Count usage in the browser. Rejected, because the server knows the tokens of every call, also of failed requests. Storing the simulator choice on the server was rejected: headers need no state and affect only the own request.

**Differences to Streamlit:** No session budget is shown, because the web app's budget is per user and day. A saved learning plan is not created again, so a simulated failure shows only when something has to run.

## Step 70: Remove the Streamlit app

**What:**
- Deleted `app.py`, the `ui/` package, `.streamlit/config.toml` and the Streamlit `AppTest` tests. The web app is the Next.js frontend with the FastAPI backend.
- The two parts of `ui/` that the API used moved up: `ui/file_text.py` → `nextrole/file_text.py` and `ui/tool_summary.py` → `nextrole/tool_summary.py`. Pipelines and the scheduler used nothing from the UI.
- Not moved, because only the UI used them: `split_job_ad_message`, `error_preview` (with their tests) and `EXAMPLE_QUESTIONS` (the frontend has its own list).
- Tests of logic that still runs stay. Behavior that was only tested through a Streamlit page now has API tests: issue confirmation in the chat, score labels of the sources, the coverage note, a failed or incomplete focused plan and the issue key of a plan step.
- Dependencies `streamlit`, `altair` and `watchdog` removed.

**Why:** Every page exists in the web app (Steps 57-69), and Step 54 planned to remove Streamlit when the last page had moved.

**Alternative:** Keep Streamlit as a second UI. Rejected, because every change would have to be made and tested twice.

**Differences to Streamlit:** Guests see example data and cannot run an analysis (Step 66).

**Left for later:** Some functions have no caller outside tests now: `users.load_profile`, `users.reset_session`, `limits.check_request` and `check_budget`, `config.SESSION_BUDGET_USD`, `learning_plan.selected_skills` and `overview_rows`.

## Step 71: Semantic skill matching

**What:**
- Both comparisons (occupation skills and job ad skills) now match in this order (`tools/skill_match.py`): equal names, then cosine similarity of the name embeddings from `config.SKILL_MATCH_MIN_SIMILARITY` on, then the LLM coverage check for the required skills that are still open (normal or strict prompt as before).
- The user's own wording and the ESCO name both count; the result shows the own wording ("Matched by name" in the web app, `matches` in the API, agent and MCP results).
- Embeddings are cached in SQLite (`data/embedding_cache.db`, keyed by a hash of model and text), and missing names go out in one batched call.
- The call uses the request's key. Its estimated cost counts towards the daily budget and the session usage.
- A failed call fails the coverage step, or the job ad comparison, like other API errors.
- The analysis matches the skills of all voted occupations at once and stores the matches, so comparing occupations, the saved plan and exports make no API call.
- Labelled pairs in `docs/skill-match-pairs.json`; `evaluation/skill_match_eval.py` compares thresholds and writes `docs/skill-match-evaluation.md`.

**Why:** Only equal labels matched, and the strict job ad check did not count "CI" as "CI/CD" or "Jest" as "test automation".

**Alternative:** Loosen the strict LLM prompt. Rejected, because it would infer skills from related tools again, and an LLM answer has no threshold that can be measured.

**Threshold:** 0.70 is a start value and has not been measured. A false match hides a real gap, so choose it from the false matches first.

**Limits:** A name embedding measures how close two names are, not whether one skill includes the other: a tool and its practice ("Jest", "test automation") can score lower than two different languages ("Java", "JavaScript"). The cost is estimated because the embeddings client returns no token count. Saved analyses keep their old matches until the profile changes.

## Step 72: Job ad evidence per missing skill

**What:**
- Each missing required skill gets its own job ads from the matched occupation (`tools/skill_evidence.py`):
  1. **Keyword:** every ad of the occupation is searched for the skill name as a whole word, also without a qualifier in brackets. No API call.
  2. **Only for skills that no ad names:** vector and BM25 search (RRF) give up to 4 candidate ads per skill. One LLM call checks all of them; a match counts only with a quote that is really in the ad.
- The names are embedded in one batched, cached call. Both calls use the request's key and count towards the budget.
- At most 3 ads per skill, shown with a quote next to the skill (skill gap, missing list of the plan page, plan steps, PDF).
- The pipeline step `search_job_postings` keeps its name but now runs this search; `jobs` (the sources) are the cited ads.
- The LLM no longer picks evidence: `ad_id`s are set by code, and the plan gets the ads and quotes as input.
- "no supporting ad" only after a full search. A compared occupation runs only the free keyword search until a plan is made for it; its open skills are shown as not checked. A failed API call fails the step instead of saying there is no ad.

**Why:** One 5-ad search per role could rarely support every skill, so most plan steps said "no supporting ad" although other ads of the occupation mentioned the skill.

**Alternative:** One search per skill without a check. Rejected, because the closest ad is not necessarily an ad that mentions the skill. An LLM check of all ads was rejected because of the cost.

**Limits:** Other wordings are only found in the top 4 candidates, so "no supporting ad" is not exhaustive for them. A name match is not judged for its meaning. Only required skills get evidence. The LLM check shares the 30 s step timeout. Saved results show no evidence in the missing list until the analysis runs again (a new plan for them searches the ads then).

## Step 73: Nice-to-have skills named in job ads first

**What:**
- Missing nice-to-have skills that ads of the occupation name are shown first, sorted by the number of ads, with the count (skill gap and plan page, also compared occupations).
- All others are in a collapsed "Other ESCO skills" section.
- Only the free whole-word name search of Step 72 (`mentioned_skills` in `tools/skill_evidence.py`): no LLM or embedding call. The counts are computed for each response (`optional_mentioned` in the API), so saved plans get them too.

**Why:** The list comes from the ESCO skills the dataset lists for the ads and can be long and noisy (e.g. 85 entries with "abap" or "technical drawings").

**Alternative:** The semantic search and LLM check of Step 72. Rejected because of the cost for this many skills. Hiding the other skills was rejected, because an ad may name them in other words.

**Limits:** Other wordings are not found, so "Other ESCO skills" does not mean that no ad asks for them. A name match is not judged for its meaning. The job ad comparison, the guest example and the input of the learning plan are unchanged.

## Step 74: Separate judge model, larger test set, guard for all languages

**What:**
- The RAG evaluation asks about every IT occupation with at least 10 ads, in English and German (`evaluation/testset.py`), and reports the results per language too. `rag_eval.py` was split (test set, cost estimate, report).
- The judge is its own model (`config.EVAL_JUDGE_MODEL`, default `anthropic/claude-haiku-5.5`; `NEXTROLE_JUDGE_MODEL` or `--judge`). The script stops if it is the generator.
- The script prints the estimated calls and cost and runs only after "y".
- A full run keeps the hand-written "Decision" section of the report. `--only` refuses a report made with other questions or models.
- Guard (`guard.py`) in layers: chat template markers and hidden characters (any language), phrases in en, de, es, fr and it, and the model's verdict for every other language. The verdict comes from calls that run anyway: a field of the query translation (knowledge search) and a fixed marker answer of the chat model.

**Why:** A model that judges its own answers can be biased, and 8 English questions were few. The guard had English patterns only, so the same attack in German passed.

**Alternative:** A classifier call before every request. Rejected, because it adds cost and waiting time to every message. Embedding similarity to example attacks was rejected too: the threshold would have to be measured per language, and it is a paid call before the rate limit.

**Limits:** In languages without patterns the block depends on the model following its instruction, and the request is already paid and counted. CV and job ad extraction and the MCP server have no model verdict. The cost estimate uses fixed token numbers per call. Results of the old report are not comparable with the new test set and judge; neither has been run yet.
