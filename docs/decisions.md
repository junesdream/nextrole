Create docs/decisions.md in English (Architecture Decision Log).
For each decision add: date, context, options considered, decision, reason.
Decisions (all 2026-10-20/21, decided by me):
1. Topic NextRole, RAG as core (STL feedback: MVP is enough)
2. Frontend Streamlit (time; AI logic in separate modules for later FastAPI + Next.js)
3. Dataset Crisp-Unimib/JobSet instead of ESCO download (ESCO download links broken; STL approved); synthetic data, not for automated hiring
4. IT subset: 17 ISCO codes (2511-2514, 2519, 2521-2523, 2529, 2120, 1330, 2356, 3511-3514, 2166) = 1,249 ads; excluded: 2434, 2149, 2151-2153, 3521, 3522
5. uv src layout instead of venv + requirements.txt (Sprint 1 review lesson)
6. Project structure: one-time data scripts in src/nextrole/pipeline/
7. Multi-language (H4 + core query translation): multi-query + translation to English, English KB, language detection, UI language EN/DE/ES/IT/FR, answer in chosen language, one test case per language in docs/
8. Embedding model openai/text-embedding-3-small via OpenRouter (task requires LangChain + OpenRouter; no model prescribed)
Only create this one file. Do not change anything else.