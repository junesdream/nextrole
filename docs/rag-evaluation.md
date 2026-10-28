# RAG evaluation: full ads vs. chunks

Goal: find out whether retrieval works better with whole job ads (A) or with chunks (B), measured with a hit rate and four ragas metrics.

- Date: 2026-10-22
- LLM (answer + judge): `openai/gpt-5-mini`, embeddings: `openai/text-embedding-3-small`
- Retrieval: `multi_query_search`, k=4; A = `job_postings_full` (1 ad = 1 document), B = `job_postings` (chunk size 1000, overlap 200)
- Cost of this run: 192 LLM calls, USD 0.2570 (embeddings not counted)

## Test set

8 questions, one per occupation with the most ads ([rag-testset.json](rag-testset.json)). Reference = the top 10 required skills of the occupation (in >= 30% of its ads), taken from the CSV.

| occupation | ads | question |
|---|---|---|
| Information and communications technology service managers | 162 | What skills does an information and communication technology service manager need? |
| Systems analysts | 162 | What skills does a system analyst need? |
| Database and network professionals not elsewhere classified | 153 | What skills does a database and network professional not elsewhere classified need? |
| Graphic and multimedia designers | 117 | What skills does a graphic and multimedia designer need? |
| Software and applications developers and analysts not elsewhere classified | 112 | What skills does a software and application developer and analyst not elsewhere classified need? |
| Software developers | 95 | What skills does a software developer need? |
| Web and multimedia developers | 85 | What skills does a web and multimedia developer need? |
| Database designers and administrators | 75 | What skills does a database designer and administrator need? |

## Metrics

- **hit_rate**: share of questions where the top result belongs to the target occupation.
- **context_precision**: are the useful contexts ranked at the top? (LLM judge vs. reference)
- **context_recall**: how much of the reference is covered by the retrieved contexts?
- **faithfulness**: share of answer claims supported by the retrieved contexts (no hallucination).
- **answer_relevancy**: how well the answer addresses the question (embedding similarity of generated questions).
- **avg latency**: retrieval (incl. query translation) + answer, per question.

## Results

| strategy | hit_rate | context_precision | context_recall | faithfulness | answer_relevancy | avg latency |
|---|---|---|---|---|---|---|
| A: full ads | 0.50 | 0.94 | 0.75 | 0.94 | 0.57 | 13.6 s |
| B: chunks 1000/200 | 0.62 | 0.70 | 0.49 | 0.96 | 0.47 | 13.3 s |
| C: hybrid full ads | 0.50 | 0.86 | 0.50 | 0.97 | 0.65 | 11.0 s |

## Result

**A: full ads** wins on 3 of 5 quality metrics.

- A: full ads is better on: context_precision, context_recall, answer_relevancy
- B: chunks 1000/200 is better on: hit_rate, faithfulness
- Faster on average: B: chunks 1000/200

Why (interpretation): a full ad contains its whole skill list in one document, which helps context_recall (more required skills in 4 results). Chunks are shorter and more focused, which helps context_precision but can cut a skill list in half. The numbers above show which effect is stronger on this data.

## Decision

- **Agent and Skill gap & plan use A (full ads):** `config.COLLECTION_JOBS_AGENT = COLLECTION_JOBS_FULL`.
  This covers `search_job_postings`, `search_knowledge` and the majority vote in `get_occupation_requirements`.
  Reason: A has clearly higher context_precision (0.94 vs. 0.70) and context_recall (0.75 vs. 0.49),
  so the LLM gets more of the skills it needs from 4 results; with full ads every ad counts as exactly one vote.
- **Knowledge base search keeps B (chunks 1000/200, collection `job_postings`) as the default collection**,
  searched with hybrid search by default (see "Hybrid search (C)" below), with the "Compare chunking A/B"
  checkbox to show A and B side by side.
- **Trade-off:** B had the better top-1 hit_rate (0.62 vs. 0.50) and slightly higher faithfulness (0.96 vs. 0.94).
  With 8 questions, one question is 12.5 points, so the hit_rate difference is one question.
- Sources and the learning plan still show ad_id, occupation and a snippet (first 300 chars of the ad).

### Hybrid search (C)

| where | search | reason |
|---|---|---|
| Chat tool `search_knowledge` | hybrid (C), `USE_HYBRID_FOR_KNOWLEDGE = True` | Users often ask with keywords (tools, technologies) that BM25 matches exactly. C had the best answer_relevancy (0.65), faithfulness (0.97) and latency (11.0 s), with context_precision close to A (0.86 vs. 0.94). |
| Knowledge base page | hybrid by default (checkbox "Hybrid search (BM25 + vector)") | Same keyword queries as the chat; the checkbox switches back to vector search, and each hit list shows which method was used. |
| Analysis and learning plan (`search_job_postings`) | vector (A), `USE_HYBRID_FOR_ANALYSIS = False` | C has much lower context_recall (0.50 vs. 0.75), so fewer of the required skills reach the LLM. |
| Occupation vote (`get_occupation_requirements`) | vector (A), `USE_HYBRID_FOR_ANALYSIS = False` | No gain in hit_rate (0.50 for both); the vote decides the whole skill gap, so it keeps the better-tested vector search. |

## Limitations

- **Synthetic data:** JobSet ads are generated; real ads are longer and less uniform.
- **LLM judge:** ragas metrics are scored by an LLM (the same model that writes the answers), so scores can vary between runs and may be biased.
- **Small test set:** 8 questions; one wrong result changes the hit rate by 12.5 points.
- **Reference:** ESCO skill names (e.g. "use query languages") differ from ad wording, which lowers context_recall for both strategies.
- **Query variants:** each strategy runs its own query translation, so the search queries can differ slightly.
