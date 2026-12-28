# 🧭 NextRole

NextRole reads your CV, shows which skills you still need for an IT role, and builds a learning plan based on job ads.

| Profile | Skill gap |
|---|---|
| ![Profile](docs/screenshots/profile.png) | ![Skill gap](docs/screenshots/skill-gap.png) |
| **Learning plan** | **Chat** |
| ![Learning plan](docs/screenshots/learning-plan.png) | ![Chat](docs/screenshots/chat.png) |

## Pipeline

**CV → skills → [ESCO](https://esco.ec.europa.eu) → skill gap → learning plan**

The job ads in the knowledge base are synthetic. Use the results for career orientation, not for hiring decisions.

## Tech stack

- **Backend:** Python, FastAPI, LangChain, SQLite, uv
- **Frontend:** Next.js, React, TypeScript, Tailwind CSS
- **AI:** OpenRouter, Chroma, BM25
- **Quality:** pytest, Node test runner, Ruff

## Run

You need [uv](https://docs.astral.sh/uv/), Node.js 22.18+ and an [OpenRouter](https://openrouter.ai) API key. AI calls cost money.

```bash
# Terminal 1: backend (from the repo root)
cp backend/.env.example backend/.env    # add OPENROUTER_API_KEY
cd backend
uv sync
uv run python -m nextrole.pipeline.data_prep
uv run python -m nextrole.pipeline.ingest
uv run python -m nextrole.pipeline.ingest --only-full
uv run uvicorn nextrole.api.main:app --reload
```

```bash
# Terminal 2: frontend (from the repo root)
cp frontend/.env.local.example frontend/.env.local
cd frontend
npm install
npm run dev
```

Open http://localhost:3000 (not `127.0.0.1`).

## Docs

[Setup](docs/setup.md) · [Features](docs/features.md) · [Architecture](docs/architecture.md) · [Limitations](docs/limitations.md) · [Decisions](docs/decisions.md) · [MCP](docs/mcp.md)

Tests and evaluation: [RAG](docs/rag-evaluation.md) · [skill matching](docs/skill-match-evaluation.md) · [security](docs/security-tests.md) · [failures](docs/failure-tests.md) · [languages](docs/language-tests.md)
