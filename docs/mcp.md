# MCP

## Own MCP server (H6)

`backend/src/nextrole/mcp_server.py` makes the NextRole tools available to any MCP client
(Claude Code, Claude Desktop, MCP Inspector). It uses the official MCP Python SDK
(`MCPServer`, the mcp 2.x name of `FastMCP`) and runs over **stdio**.

### What it exposes

Server name: `nextrole`. Four tools that wrap the existing functions in `backend/src/nextrole/tools/`
and return their Pydantic result as JSON (`model_dump()`):

| tool | parameters | returns |
|---|---|---|
| `search_job_postings` | `role: str`, `esco_label: str \| None = None`, `k: int = 5` (1-20) | best matching job ads: `ad_id`, `esco_label`, `score`, `snippet` |
| `get_occupation_requirements` | `role: str` | matched ESCO occupation, `required` / `optional` skills, `match_score`, `votes` |
| `map_to_esco` | `skills: list[str]` | each skill mapped to the closest ESCO skill (`matched=false` if none is close) |
| `compute_skill_gap` | `user_skills: list[str]`, `required_skills: list[str]`, `optional_skills: list[str] \| None = None` | `have`, `missing`, `optional_missing`, `coverage` (required skills covered by the user's skills, with reason) |

- **Input validation:** every text input (role, filter, each skill) goes through `guard.check_user_input`
  (empty text, length limit, prompt injection patterns). Invalid input and tool errors
  (e.g. missing API key, empty knowledge base) come back as `{"error": "..."}` instead of an exception.
- **Search settings:** `search_job_postings` and `get_occupation_requirements` use the same collection and
  search method as the analysis (`COLLECTION_JOBS_AGENT`, `USE_HYBRID_FOR_ANALYSIS`).
- **Logging:** `monitoring.setup_logging` writes to `backend/logs/nextrole.log` and stderr. Nothing is printed
  to stdout, because stdout is the MCP channel.

### Run

From `backend/`. Needs the Chroma knowledge base (`uv run python -m nextrole.pipeline.ingest`) and `OPENROUTER_API_KEY`
in `.env` (used for the query embeddings).

```bash
uv run python -m nextrole.mcp_server
```

The server then waits for MCP messages on stdin; it is normally started by the client, not by hand.

### Connect it in Claude Code

From any directory, with the absolute path of the `backend/` folder:

```bash
claude mcp add nextrole -- uv run --directory <ABSOLUTE PATH TO backend/> python -m nextrole.mcp_server
```

`--directory` makes `uv` use the project environment, and `.env` is found from there.
Check with `claude mcp list` or `/mcp` inside Claude Code, then ask e.g.
"Use nextrole to find the skill gap for a web developer who knows Python and SQL."


## Demo: Claude Code as MCP client (Oleg challenge 4)

Prompt in Claude Code (second MCP client):

```
Use only the nextrole MCP tools: What are the required skills for a web developer?
Then compute my skill gap if I have Python, SQL and React.
```

Result: Claude Code called `get_occupation_requirements` → `map_to_esco` → `compute_skill_gap` (3 calls).

Coverage check runs on required skills only (speed, see decisions.md Step 23); optional skills like
"use query languages" (SQL) are compared by name only.

**Note:** The coverage check runs on required skills only (speed, see decisions.md Step 23);
optional skills like "use query languages" (SQL) are compared by name only.

**Found while testing (fixed):** the first run had no coverage check in `compute_skill_gap`, and the field
`score` in `map_to_esco` was a distance → coverage check added, field renamed to `distance`.


## Remote MCP workflow (M8, Oleg challenge 3)

NextRole is also an **MCP client**: the learning plan uses the public remote MCP server
[Context7](https://context7.com) (`https://mcp.context7.com/mcp`, streamable HTTP) to propose
learning resources per plan step.

### 1. Discover the tools

`scripts/context7_list_tools.py` connects with the official `mcp` client (`mcp.Client` with a URL =
streamable HTTP) and prints `list_tools` (names + input schemas):

```bash
uv run python scripts/context7_list_tools.py
```

Result (2026-10-23):

| tool | parameters | returns (text) |
|---|---|---|
| `resolve-library-id` | `query: str`, `libraryName: str` (both required) | list of libraries with `Title`, `Context7-compatible library ID` (e.g. `/microsoft/typescript`), description, snippet count |
| `query-docs` | `libraryId: str`, `query: str` (required), `language: str` (optional) | doc excerpts with source links |

If no library matches, `resolve-library-id` returns a tool error with the text `No libraries found ...`.

### 2. Configuration

`config.py`: `CONTEXT7_MCP_URL = "https://mcp.context7.com/mcp"`, `CONTEXT7_SNIPPET_CHARS = 400`,
`CONTEXT7_MAX_CANDIDATES = 3`. Optional `CONTEXT7_API_KEY` in `.env` (see `.env.example`) for higher rate
limits; it is sent as the HTTP header `CONTEXT7_API_KEY`. Without a key, the server works with the free limits.

### 3. Integration (`backend/src/nextrole/integrations/context7.py`)

Plan steps use ESCO skill names ("use markup languages", "sales strategies"). Searching Context7 with
these texts directly gave wrong hits (e.g. "C2PA Specifications" for a non-library skill), so an LLM
maps the skill to a library first.

1. `skill_to_library(skill)`: `get_llm()` + structured output (`LibraryChoice`), prompt
   `SKILL_TO_LIBRARY_SYSTEM` in `prompts.py` → library name or `"none"`
   ("use markup languages" → `HTML`, "Java" → `Java`, "analyse software specifications" → `none`).
2. `find_resources(skill, timeout_s=20) -> ResourceProposal` (`skill`, `library_name`, `candidates`, `status`,
   `message`, `error`): `"none"` → `not_applicable` without calling Context7; otherwise
   `resolve-library-id(query="Getting started with <library>", libraryName=<library>)` → up to 3
   `LibraryCandidate`s (`title`, `library_id`, `url` = Context7 page, e.g. `https://context7.com/w3c/html`).
3. `fetch_snippet(candidate, skill) -> DocsSnippet`: `query-docs` for the **chosen** candidate only;
   the excerpt is plain text (code blocks, `Source:` lines, separators and `#` removed), max 400 characters.

| status | when |
|---|---|
| `found` | 1-3 library candidates |
| `not_applicable` | the LLM found no library for the skill: "No library documentation for this skill (Context7 covers libraries and frameworks only)." |
| `not_found` | Context7 has no library for the mapped name |
| `error` | LLM error, timeout (`asyncio.wait_for` + HTTP/read timeout = `timeout_s`), connection or HTTP error, other tool error; `error` holds a clear message |

Both functions never raise; the MCP client wraps errors in `ExceptionGroup`s, which are unwrapped for the
message. **Monitoring:** every Context7 call writes one log line (step `context7`) to `backend/logs/nextrole.log`
with skill, status, library / candidates, duration and error (`WARNING` for errors); the LLM call is
logged with tokens and cost (step `skill_to_library`) by the `UsageTracker`.

### 4. UI (Learning plan page)

Each plan step has a button **Find learning resources (Context7)**:

1. Up to 3 candidate libraries are shown as a radio choice (name + link).
2. Only the chosen library's docs excerpt is loaded (`GET /learning-plan/steps/{number}/resources/snippet`).
3. The user can edit the **link text** and confirm with **Add to plan** (human in the loop:
   nothing is added without confirmation).
4. Accepted resources are stored in `PlanStep.resources` of the plan saved for the account (`learning_plans.py`)
   and listed under the step. The same URL twice is not added again (`add_resource`, idempotent).
5. `not_applicable`, `not_found` and `error` are shown as info / error messages; the plan stays unchanged.

The button counts as a request for the rate limit and daily budget (the skill mapping is an LLM call).

### 5. Export

`PlanStep.resources: list[dict]` (`title`, `url`, `library`; default empty) is in the PDF ("Resource: ..."),
CSV (column `resources`, `title <url>` separated by `;`) and JSON export. The field is hidden from the
LLM schema (`SkipJsonSchema`), so the plan LLM never makes up resources.

### 6. Tests

`tests/test_context7.py` mocks the MCP client and the LLM (no network): 3 candidates (of 4 libraries),
not_applicable (Context7 not called), `"none"` → None mapping, LLM error, not_found, plain-text snippet
without code, timeout → error, connection error in an `ExceptionGroup` → error, tool error → error,
duplicate add ignored, CSV export.
