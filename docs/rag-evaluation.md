# RAG evaluation: full ads vs. chunks

Goal: find out whether retrieval works better with whole job ads (A) or with chunks (B), and whether hybrid search (C) improves on A, measured with a hit rate and four ragas metrics.

- Date: 2026-12-28
- Setup: 28 questions (de 14, en 14), generator `openai/gpt-5-mini`, judge `anthropic/claude-haiku-5.5`
- Embeddings: `openai/text-embedding-3-small`
- Retrieval: `multi_query_search`, k=4; A = `job_postings_full` (1 ad = 1 document), B = `job_postings` (chunk size 1000, overlap 200), C = `job_postings_full` with hybrid search (BM25 + vector, RRF)
- Cost of this run: 988 LLM calls, USD 0.7352 (embeddings not counted)

## Test set

28 questions, English and German per occupation ([rag-testset.json](rag-testset.json)). Reference = the top 10 required skills of the occupation (in >= 30% of its ads), taken from the CSV.

| occupation | ads | language | question |
|---|---|---|---|
| Information and communications technology service managers | 162 | en | What skills does an information and communication technology service manager need? |
| Information and communications technology service managers | 162 | de | Welche Skills braucht man als IT-Service-Manager? |
| Systems analysts | 162 | en | What skills does a system analyst need? |
| Systems analysts | 162 | de | Welche Skills braucht man als Systemanalytiker? |
| Database and network professionals not elsewhere classified | 153 | en | What skills does a database and network professional not elsewhere classified need? |
| Database and network professionals not elsewhere classified | 153 | de | Welche Skills braucht man als Datenbank- und Netzwerkspezialist in einem Spezialgebiet? |
| Graphic and multimedia designers | 117 | en | What skills does a graphic and multimedia designer need? |
| Graphic and multimedia designers | 117 | de | Welche Skills braucht man als Grafik- und Multimediadesigner? |
| Software and applications developers and analysts not elsewhere classified | 112 | en | What skills does a software and application developer and analyst not elsewhere classified need? |
| Software and applications developers and analysts not elsewhere classified | 112 | de | Welche Skills braucht man als Softwareentwickler oder -analytiker in einem Spezialgebiet? |
| Software developers | 95 | en | What skills does a software developer need? |
| Software developers | 95 | de | Welche Skills braucht man als Softwareentwickler? |
| Web and multimedia developers | 85 | en | What skills does a web and multimedia developer need? |
| Web and multimedia developers | 85 | de | Welche Skills braucht man als Web- und Multimediaentwickler? |
| Database designers and administrators | 75 | en | What skills does a database designer and administrator need? |
| Database designers and administrators | 75 | de | Welche Skills braucht man als Datenbankentwickler und -administrator? |
| Mathematicians, actuaries and statisticians | 72 | en | What skills does a mathematician, actuary and statistician need? |
| Mathematicians, actuaries and statisticians | 72 | de | Welche Skills braucht man als Mathematiker oder Statistiker? |
| Applications programmers | 60 | en | What skills does an application programmer need? |
| Applications programmers | 60 | de | Welche Skills braucht man als Anwendungsprogrammierer? |
| Information and communications technology user support technicians | 60 | en | What skills does an information and communication technology user support technician need? |
| Information and communications technology user support technicians | 60 | de | Welche Skills braucht man als IT-Supporttechniker? |
| Computer network professionals | 42 | en | What skills does a computer network professional need? |
| Computer network professionals | 42 | de | Welche Skills braucht man als Netzwerkspezialist? |
| Systems administrators | 16 | en | What skills does a system administrator need? |
| Systems administrators | 16 | de | Welche Skills braucht man als Systemadministrator? |
| Information and communications technology operations technicians | 10 | en | What skills does an information and communication technology operation technician need? |
| Information and communications technology operations technicians | 10 | de | Welche Skills braucht man als IT-Betriebstechniker? |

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
| A: full ads | 0.54 | 0.92 | 0.54 | 0.93 | 0.66 | 8.3 s |
| B: chunks 1000/200 | 0.54 | 0.94 | 0.26 | 0.90 | 0.61 | 7.7 s |
| C: hybrid full ads | 0.50 | 0.94 | 0.49 | 0.89 | 0.69 | 8.7 s |

### By question language

| strategy (language) | hit_rate | context_precision | context_recall | faithfulness | answer_relevancy | avg latency |
|---|---|---|---|---|---|---|
| A: full ads (de) | 0.50 | 0.92 | 0.53 | 0.93 | 0.62 | 8.3 s |
| A: full ads (en) | 0.57 | 0.93 | 0.55 | 0.92 | 0.69 | 8.2 s |
| B: chunks 1000/200 (de) | 0.50 | 0.95 | 0.14 | 0.86 | 0.61 | 7.9 s |
| B: chunks 1000/200 (en) | 0.57 | 0.92 | 0.38 | 0.94 | 0.62 | 7.5 s |
| C: hybrid full ads (de) | 0.50 | 0.95 | 0.56 | 0.86 | 0.68 | 8.7 s |
| C: hybrid full ads (en) | 0.50 | 0.94 | 0.43 | 0.92 | 0.69 | 8.7 s |

## Result

No clear winner: several strategies win on the same number of quality metrics.

- A: full ads is best on: context_recall, faithfulness
- B: chunks 1000/200 is best on: -
- C: hybrid full ads is best on: context_precision, answer_relevancy
- Faster on average: B: chunks 1000/200

Why (interpretation): a full ad contains its whole skill list in one document, which helps context_recall (more required skills in 4 results). Chunks are shorter and more focused, which helps context_precision but can cut a skill list in half. The numbers above show which effect is stronger on this data.

## Decision

**The numbers show no clear winner.** The current setup is kept; it is a judgement about which metric matters
for this app, not a proven result.

- **Agent and Skill gap & plan use A (full ads):** `config.COLLECTION_JOBS_AGENT = COLLECTION_JOBS_FULL`.
  This covers `search_job_postings`, `search_knowledge` and the majority vote in `get_occupation_requirements`.
  Reason: context_recall matters most here, because a required skill that is not retrieved cannot reach the LLM.
  A recalls much more than B (0.54 vs. 0.26). With full ads every ad also counts as exactly one vote.
- **What speaks against it:** B has slightly higher context_precision (0.94 vs. 0.92), is faster (7.7 s vs. 8.3 s)
  and ties A on hit_rate (0.54). A is ahead of B on faithfulness (0.93 vs. 0.90) and answer_relevancy
  (0.66 vs. 0.61).
- **Recall is low for every strategy** (at most 0.54), so A is the better option here, not a good one.
- **Knowledge base search keeps B (chunks 1000/200, collection `job_postings`) as the default collection**,
  searched with hybrid search by default, with the "Compare chunking A/B" checkbox to show A and B side by side.
  Hybrid search on chunks was not measured (C uses full ads).
- With 28 questions, one question is about 3.6 points. The hit_rate difference between A and C (0.54 vs. 0.50)
  is one question.
- Sources and the learning plan still show ad_id, occupation and a snippet (first 300 chars of the ad).

### Hybrid search (C)

| where | search | reason |
|---|---|---|
| Chat tool `search_knowledge` | hybrid (C), `USE_HYBRID_FOR_KNOWLEDGE = True` | Users often ask with keywords (tools, technologies) that BM25 matches exactly; this test set has no such keyword queries. C has the best answer_relevancy (0.69) and ties B on context_precision (0.94), but has the lowest faithfulness (0.89) and hit_rate (0.50) and is the slowest (8.7 s). |
| Knowledge base page | hybrid by default (checkbox "Hybrid search (BM25 + vector)") | Same keyword queries as the chat; the checkbox switches back to vector search, and each hit list shows which method was used. |
| Analysis and learning plan (`search_job_postings`) | vector (A), `USE_HYBRID_FOR_ANALYSIS = False` | C has slightly lower context_recall (0.49 vs. 0.54). The gap is small and differs by language: A leads in English (0.55 vs. 0.43), C in German (0.56 vs. 0.53). |
| Occupation vote (`get_occupation_requirements`) | vector (A), `USE_HYBRID_FOR_ANALYSIS = False` | C does not improve hit_rate (0.50 vs. 0.54). |

## Limitations

- **Synthetic data:** JobSet ads are generated; real ads are longer and less uniform.
- **LLM judge:** ragas metrics are scored by an LLM (not the one that writes the answers), so scores can vary between runs.
- **Small test set:** 28 questions; the two languages ask about the same occupations, so they are not independent samples.
- **German questions:** the ragas judge prompts and the reference skills are English, so German scores (especially answer_relevancy) may be lower for this reason alone.
- **Reference:** ESCO skill names (e.g. "use query languages") differ from ad wording, which lowers context_recall for all strategies.
- **Query variants:** each strategy runs its own query translation, so the search queries can differ slightly.
