# Setup, configuration and testing

[← README](../README.md)

Run the `uv` commands from `backend/` and the `npm` commands from `frontend/`. You need [uv](https://docs.astral.sh/uv/) and Node.js 22.18 or newer.

## 1. Install dependencies

```bash
cd backend
uv sync
cd ../frontend
npm install
```

## 2. Configure `.env`

From the repo root:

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
| `NEXTROLE_JUDGE_MODEL` | Optional | Judge model of the RAG evaluation; empty uses the default in `config.py`. |
| `NEXTROLE_DEV` | Optional, not in `.env.example` | `NEXTROLE_DEV=1` shows the failure simulator under *AI settings* (developer only). |

Without `GITHUB_TOKEN` / `GITHUB_REPO` the "Create GitHub issue" and "Confirm & create" buttons are disabled with a hint; everything else works.

### Fine-grained GitHub token (Issues only, one repository)

1. GitHub → *Settings* → *Developer settings* → *Personal access tokens* → *Fine-grained tokens* → *Generate new token*.
2. *Repository access*: **Only select repositories** → pick the one repository for your learning plan issues.
3. *Repository permissions*: **Issues: Read and write** (nothing else).
4. Put the token in `GITHUB_TOKEN` and the repository in `GITHUB_REPO` (e.g. `your-name/nextrole-learning-plan`).

The token is only sent as an `Authorization` header to the GitHub API and is never logged.

## 3. Build the knowledge base

From `backend/`:

```bash
uv run python -m nextrole.pipeline.data_prep          # download JobSet, keep the IT subset
uv run python -m nextrole.pipeline.ingest             # job_postings, skills, occupations
uv run python -m nextrole.pipeline.ingest --only-full # job_postings_full (used by agent and analysis)
uv run python -m nextrole.pipeline.live_update        # optional: live ads from Arbeitnow
```

## 4. Start the app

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

Optional, the own MCP server (normally started by the MCP client, see [mcp.md](mcp.md)):

```bash
uv run python -m nextrole.mcp_server
```

## 5. Open in the browser

http://localhost:3000 (use `localhost`, not `127.0.0.1`: the API allows only this origin, and the login cookie is not sent otherwise)

## Sign up and sign in

- **Continue as guest** shows fixed example data on Profile, Skill gap, Learning plan and Chat; nothing is saved.
- **Register:** username (3-30 characters: letters, digits, `.`, `_`, `-`), password (at least 8 characters, max. 72 bytes), repeat the password. You are logged in right away.
- **Log in:** a failed login always shows the same message; login and register share a limit of 5 attempts per minute per client IP.
- The login is an HttpOnly session cookie that lasts 7 days.

## Testing and quality

From `backend/`:

```bash
uv run pytest                                            # unit + API tests, no API calls
uvx ruff check .                                         # lint the backend
uv run python -m nextrole.evaluation.failure_check       # recovery tests, no API calls -> docs/failure-tests.md
uv run python -m nextrole.evaluation.rag_eval            # A/B/C RAG evaluation (LLM calls) -> docs/rag-evaluation.md
uv run python -m nextrole.evaluation.rag_eval --only C   # only the hybrid row
uv run python -m nextrole.evaluation.skill_match_eval    # threshold test -> docs/skill-match-evaluation.md
uv run python -m nextrole.evaluation.language_check      # 5 languages -> docs/language-tests.md
uv run python -m nextrole.evaluation.security_check      # guard + CV injection -> docs/security-tests.md
```

`rag_eval` needs `job_postings_full` (`ingest --only-full`). External services are mocked in the tests (fake chat model, `httpx.MockTransport` for GitHub). The frontend checks run from `frontend/`: `npm test` and `npm run lint`.
