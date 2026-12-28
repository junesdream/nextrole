# 🧭 NextRole

![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![LangChain](https://img.shields.io/badge/LangChain-1C3C3C?logo=langchain&logoColor=white)
![Chroma](https://img.shields.io/badge/Chroma-vector%20store-FC521F)
![Next.js](https://img.shields.io/badge/Next.js-000000?logo=nextdotjs&logoColor=white)
![React](https://img.shields.io/badge/React-20232A?logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white)
![Tailwind CSS](https://img.shields.io/badge/Tailwind%20CSS-06B6D4?logo=tailwindcss&logoColor=white)

NextRole reads your CV, shows which skills you still need for an IT role, and builds a learning plan based on job ads. It maps your skills to [ESCO](https://esco.ec.europa.eu), the European skills classification, and shows the evidence behind each missing skill.

| Profile | Skill gap |
|---|---|
| ![Profile](docs/screenshots/profile.png) | ![Skill gap](docs/screenshots/skill-gap.png) |
| **Learning plan** | **Chat** |
| ![Learning plan](docs/screenshots/learning-plan.png) | ![Chat](docs/screenshots/chat.png) |

## Architecture

```
Next.js UI ──► FastAPI ──┬──► LangChain agent (chat) ──┐
                         └──► analysis pipeline ───────┼──► OpenRouter (LLMs, embeddings)
                                                       └──► Chroma + BM25 (job ads, ESCO skills)
```

Details: [docs/architecture.md](docs/architecture.md)

## Features

| Feature | What it does |
|---|---|
| Skill gap | Compares your skills with what job ads require for an occupation |
| Learning plan | Up to 6 steps with deliverables, duration and job ad evidence |
| Career chat | Agent with tools; compares your CV with a pasted or attached job ad |
| RAG search | Query translation and hybrid search; questions in 5 languages |
| Integrations | GitHub issues after your approval, Context7 resources, own MCP server |
| Accounts and safety | Saved profile and memory, input guard, rate limit and daily budget |

## Quickstart

You need [uv](https://docs.astral.sh/uv/), Node.js 22.18+ and an [OpenRouter](https://openrouter.ai) API key. AI calls cost money.

```bash
# Terminal 1: backend
cp backend/.env.example backend/.env    # add OPENROUTER_API_KEY
cd backend
uv sync
uv run python -m nextrole.pipeline.data_prep
uv run python -m nextrole.pipeline.ingest
uv run python -m nextrole.pipeline.ingest --only-full
uv run uvicorn nextrole.api.main:app --reload
```

```bash
# Terminal 2: frontend
cp frontend/.env.local.example frontend/.env.local
cd frontend
npm install
npm run dev
```

Open http://localhost:3000 (not `127.0.0.1`).

## Usage

1. Register or log in. **Continue as guest** shows example data only.
2. Fill in **Profile** with your CV, skills and target role.
3. Open **Skill gap** to compare your skills with the occupation.
4. Open **Learning plan** and click **Analyze my profile**.
5. On a plan step, click **Create GitHub issue** (needs a [GitHub token](docs/setup.md)), edit the preview and confirm.
6. Ask the **Chat**, for example *"Show me job ads that fit my profile."*

## Evaluation

- **RAG (28 questions):** no clear winner; full ads reach 0.54 context recall and 0.93 faithfulness ([report](docs/rag-evaluation.md)).
- **Skill matching (40 pairs):** name similarity alone at threshold 0.7 has precision 0.75 and recall 0.45 ([report](docs/skill-match-evaluation.md)).
- **Checks:** [security](docs/security-tests.md) 7/7, [failure recovery](docs/failure-tests.md) 7/7, [languages](docs/language-tests.md) 5/5.

## Known limitations

- The base job ads are synthetic: use the results for career orientation, not for hiring decisions.
- Skill extraction can differ slightly between two runs on the same CV.
- Related skills can be missed, for example "Jest" may not count as "test automation".
- Retrieval recall is low: at most 0.54 in the RAG evaluation.

All findings: [docs/limitations.md](docs/limitations.md)

## Documentation

| File | Content |
|---|---|
| [setup.md](docs/setup.md) | Installation, configuration, sign-in, testing |
| [features.md](docs/features.md) | All features, demo path, accounts, security |
| [architecture.md](docs/architecture.md) | Tech stack, components, modules, knowledge base |
| [limitations.md](docs/limitations.md) | Findings, limitations, next steps |
| [decisions.md](docs/decisions.md) | Decision log |
| [mcp.md](docs/mcp.md) | Own MCP server and Context7 |

Jun (@junesdream) – AI Engineering • Software & Full-Stack Development
