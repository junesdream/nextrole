# Findings, limitations and next steps

[← README](../README.md)

## Findings and limitations

- **ESCO names differ from CV words:** "SQL" did not match "use query languages", so the gap listed SQL as missing → added an LLM coverage check before the gap calculation.
- **"AI Engineer" is not an ISCO occupation:** searching the occupations collection gave a wrong match → the occupation is chosen by majority vote over the top 20 job ad hits.
- **Chroma always returns a hit:** without a threshold, "FastAPI" became "Swift" → CV skills map to ESCO only if the distance is ≤ 0.8.
- **Speed:** an analysis takes some time, mostly the LLM calls (coverage check, evidence check, learning plan); the duration of each step is shown live, and a saved plan is shown again without a new call.
- **Synthetic data:** JobSet ads are generated, so skill shares are indicative, not real market statistics.
- **Generation leftovers in JobSet:** some ads start with "Here is a rewritten job description..."; one ad contained only that line (removed by the 200-char minimum), others remain.
- **Placeholders in JobSet:** some ads contain template placeholders like "[Insert Salary]" (6 ads), "[Insert Date]" or "[Insert Location]".
- **ESCO lists marketing skills for "Web and multimedia developers":** e.g. "social media marketing techniques" and "plan digital marketing" appear in many of its ads, so they can show up in a web developer's gap.
- **The live digest matches by role, not by seniority:** new live ads are matched to the target role by vector distance (≤ 1.25); there is no seniority filter, so a junior gets senior ads too.
- **The scheduler worker needs its own terminal:** scheduled live updates run only while `uv run python -m nextrole.pipeline.scheduler` runs next to the app.
- **Regex guard:** it only catches known patterns; new phrasings rely on the system prompt layer.
- **Hybrid search is not always better:** in the [current RAG evaluation](rag-evaluation.md) it had the best answer relevancy (0.69), but lower context recall than vector search on full ads (0.49 vs. 0.54) and lower faithfulness (0.89 vs. 0.93).
- **Arbeitnow promo line:** Arbeitnow appends a rotating promo line, so every ad looked "updated" → content hash over normalized title, company, location and description without the promo line.
- **LLM added unselected skills to a focused plan** (4 steps for 2 selected skills) → a Python filter after the LLM call keeps only the selected skills and warns about selected skills without a step.
- **Evidence per skill is not exhaustive for other wordings:** every ad of the matched occupation is searched for the skill name, but if none names it, only the 4 closest ads are checked by the LLM before the app says "no supporting ad". A name match is not judged for meaning (e.g. "no Docker needed" counts).
- **CV skill extraction is not fully deterministic:** two analyses of the same CV can extract slightly different skills.
- **Max. 6 plan steps:** a full plan can leave missing skills out; the coverage caption names them.
- **GitHub idempotency key must not depend on LLM output:** the first key used plan content, so a regenerated plan would have created a duplicate → key = user + target role + ESCO skill name only.
- **The limits are per account:** anyone who can register a new account gets a new budget. The login limit and the per-user locks live in memory, so they are per API process.
- **The RAG evaluation is limited:** 28 questions, scored by an LLM judge; the English and German questions cover the same occupations. The language tests ran on the chunked collection `job_postings`, not on `job_postings_full`, which the agent uses.
- **Full CV in every chat turn:** the chat sends the whole CV with every turn, which costs tokens.
- **Context7 suggestions can be off-topic** (for example clang-uml, a C++ tool, for object-oriented modelling), because an LLM maps the skill to a library. That is why the user chooses and confirms the library before "Add to plan".
- **Job ad extraction depends on the LLM:** which skills are extracted from an ad, and how they are named, can vary between runs.
- **No image-only PDFs or screenshots for job ads:** the chat reads text from PDF and TXT files only; a scanned PDF or a screenshot has no text to read.
- **No learning plan for a specific job ad yet:** the job ad comparison is not used for the learning plan.
- **Related skills can still be missed.** Equal names, similar names (embedding similarity, `SKILL_MATCH_MIN_SIMILARITY`) and, for required skills, an LLM check count; in the job ad comparison that check accepts only the same skill, a direct synonym or an abbreviation. Name similarity does not know that a tool belongs to a practice, so "Jest" may not count as "test automation". In the [threshold test](skill-match-evaluation.md) (40 pairs), name similarity alone at the configured 0.7 reached precision 0.75 and recall 0.45.

## Next steps

- Course challenges still open: public deployment, Telegram / Slack bot, editable workspace next to the chat, handoff export ([details](requirements.md))
- A RAG test set with independent questions, and a second judge model
- More stable skill extraction (e.g. reuse the extracted skills of the same CV; gpt-5-mini accepts no temperature setting)
- Filter JobSet generation leftovers ("Here is a rewritten job description...") in data prep
- Re-run the language tests on `job_postings_full`, the collection the agent uses
- Send the CV only in the first chat turn and reuse the extracted skills and skill gap afterwards, to save tokens
- A learning plan for a specific job ad
- Read job ads from screenshots and image-only PDFs with a vision model
