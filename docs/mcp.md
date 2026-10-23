# MCP

## Own MCP server (H6)

`src/nextrole/mcp_server.py` makes the NextRole tools available to any MCP client
(Claude Code, Claude Desktop, MCP Inspector). It uses the official MCP Python SDK
(`MCPServer`, the mcp 2.x name of `FastMCP`) and runs over **stdio**.

### What it exposes

Server name: `nextrole`. Four tools that wrap the existing functions in `src/nextrole/tools/`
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
- **Logging:** `monitoring.setup_logging` writes to `logs/nextrole.log` and stderr. Nothing is printed
  to stdout, because stdout is the MCP channel.

### Run

Needs the Chroma knowledge base (`uv run python -m nextrole.pipeline.ingest`) and `OPENROUTER_API_KEY`
in `.env` (used for the query embeddings).

```bash
uv run python -m nextrole.mcp_server
```

The server then waits for MCP messages on stdin; it is normally started by the client, not by hand.

### Connect it in Claude Code

From any directory, with the absolute path of this project:

```bash
claude mcp add nextrole -- uv run --directory <ABSOLUTE PROJECT PATH> python -m nextrole.mcp_server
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
