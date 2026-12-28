# 🧭 NextRole

**A RAG-powered career coach for people moving into IT.**
CV → skills → skill gap → learning plan backed by job ads.

Turing College · AI Engineering · Sprint 2 project

## What it does

You enter your CV (text or PDF) and a target IT role. NextRole extracts your skills, maps them to the [ESCO](https://esco.ec.europa.eu) skill taxonomy, compares them with what job ads for that occupation ask for, and builds a prioritized learning plan. Each step shows the job ads behind it, or says "no supporting ad".

It helps applicants orient themselves. It does not rank or screen candidates.

## Main features

- **Skill gap analysis** against 1,248 IT job ads (synthetic data), with a chart to compare occupations
- **Learning plan** with deliverables, durations and evidence; export as PDF, CSV or JSON
- **Chat agent** with 9 tools, including comparing your CV with a pasted job ad
- **RAG** with query translation, hybrid search (BM25 + vector) and answers in 5 languages
- **Integrations:** GitHub issues (only after you confirm), Context7 learning resources, own MCP server, live job ads from Arbeitnow
- **Operations:** accounts, rate limit and daily budget, cost tracking, analytics, retry and fallback model, prompt injection guard

## Screenshots

| Profile | Skill gap |
|---|---|
| ![Profile](docs/screenshots/profile.png) | ![Skill gap](docs/screenshots/skill-gap.png) |
| **Learning plan** | **Chat** |
| ![Learning plan](docs/screenshots/learning-plan.png) | ![Chat](docs/screenshots/chat.png) |

## Tech stack

| Area | Tools |
|---|---|
| Backend | Python 3.12+, FastAPI, LangChain v1, Pydantic, SQLite, uv |
| Frontend | Next.js, React, TypeScript, Tailwind CSS |
| AI | OpenRouter (GPT-5 mini default, Claude Haiku 5.5, Gemini 3.8 Flash), `text-embedding-3-small`, Chroma, rank-bm25, RAGAs |
| Quality | pytest, Node test runner, Ruff |

## Run locally

You need [uv](https://docs.astral.sh/uv/), Node.js 22.18+ and an [OpenRouter](https://openrouter.ai) API key. LLM and embedding calls cost money.

```bash
# Install and configure (from the repo root)
cp backend/.env.example backend/.env                 # add OPENROUTER_API_KEY
cp frontend/.env.local.example frontend/.env.local

# Build the knowledge base and start the API
cd backend
uv sync
uv run python -m nextrole.pipeline.data_prep
uv run python -m nextrole.pipeline.ingest
uv run python -m nextrole.pipeline.ingest --only-full
uv run uvicorn nextrole.api.main:app --reload
```

```bash
# Second terminal, from the repo root
cd frontend
npm install
npm run dev
```

Open http://localhost:3000 (use `localhost`, not `127.0.0.1`). Details: [setup guide](docs/setup.md).

## Evaluation results

RAG evaluation from 2026-12-28: 28 questions (14 English, 14 German), answers by GPT-5 mini, judged by Claude Haiku 5.5. Higher is better, except latency.

| Retrieval strategy | Hit rate | Context precision | Context recall | Faithfulness | Answer relevancy | Avg. latency |
|---|---|---|---|---|---|---|
| A: full ads | 0.54 | 0.92 | 0.54 | 0.93 | 0.66 | 8.3 s |
| B: chunks 1000/200 | 0.54 | 0.94 | 0.26 | 0.90 | 0.61 | 7.7 s |
| C: hybrid, full ads | 0.50 | 0.94 | 0.49 | 0.89 | 0.69 | 8.7 s |

How to read this:

- **There is no clear winner.**
- **Retrieval still misses a lot.** The top result belongs to the target occupation in only about half of the questions, and context recall is at most 0.54.
- **Full ads recall much more than chunks** (0.54 vs. 0.26). Against hybrid search the lead is small (0.54 vs. 0.49).
- **The test is limited.** The job ads are synthetic, scores come from an LLM judge, and the English and German questions cover the same occupations.

Full report and decision: [docs/rag-evaluation.md](docs/rag-evaluation.md).

## Known limitations

- The data is synthetic: for learning and career orientation only, not for hiring decisions.
- Matching skills with different names is imperfect. At the current threshold it [found 45% of matching pairs, with 75% precision](docs/skill-match-evaluation.md).
- Not publicly deployed. There is no e-mail verification or password reset.

More: [findings and limitations](docs/limitations.md).

## Documentation

- [Features, accounts and security](docs/features.md)
- [Architecture and knowledge base](docs/architecture.md)
- [Setup, configuration and testing](docs/setup.md)
- [Findings, limitations and next steps](docs/limitations.md)
- [Course requirements coverage](docs/requirements.md)
- [Decision log](docs/decisions.md) · [MCP](docs/mcp.md)
- Test reports: [security](docs/security-tests.md) · [failures](docs/failure-tests.md) · [languages](docs/language-tests.md)

## Author

**Jun** ([@junesdream](https://github.com/junesdream))
