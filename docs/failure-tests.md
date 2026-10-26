# Failure tests

Goal: NextRole recovers from failures instead of crashing, and never shows partial results as complete.

Recovery in NextRole (`resilience.py`):
1. **Tool wrapper** (`call_tool`): every agent tool and analysis step runs with a timeout (`TOOL_TIMEOUT_S` = 30 s). Exceptions and timeouts become `{"status": "error", "tool", "reason", "retryable"}`; the system prompt tells the coach to say what is missing.
2. **LLM retry + fallback** (`call_with_fallback`): a rate limit / API error is retried once after 2 s, then the call goes to `anthropic/claude-haiku-5.5`. The chat shows "Answered with fallback model …".
3. **Partial analysis**: finished steps are kept; the plan page shows ✅ / ⚠️ per step and "Retry failed steps" runs only from the failed step. No learning plan is built from a partial analysis.
4. **Events**: every failure, retry and fallback is logged (types `error`, `retry`, `fallback`) for the Analytics page.

- Date: 2026-10-26
- Failures come from the developer failure simulator (`NEXTROLE_DEV=1`).
- No API calls: the LLM is a scripted fake model, analysis steps are mocked; timeouts use 1 s instead of 30 s.

| scenario | expected | result | pass |
|---|---|---|---|
| tool_unavailable: agent tool map_to_esco | turn finishes; tool returns status=error, retryable=true; error event | turn finished; tool result status=error, retryable=True; 1 error | ✅ |
| tool_unavailable: analysis step search_job_postings | 5/6 steps kept; retry runs only the failed step | 1st run: 5/6 done, failed at search_job_postings; retry: complete=True, extract_skills ran 1x | ✅ |
| timeout: agent tool get_occupation_requirements (1 s) | error result 'timeout' after ~1 s; turn finishes | error after 1.0 s: no result within 1 s (timeout); 1 error | ✅ |
| timeout: analysis step check_skill_coverage | no gap/plan from partial data; retry resumes at the failed step | failed at check_skill_coverage (no gap, no plan); retry from there: complete=True | ✅ |
| llm_rate_limit: agent (chat) | 1 retry, then fallback anthropic/claude-haiku-5.5 answers; fallback shown | answer by anthropic/claude-haiku-5.5; 2 error, 1 retry, 1 fallback | ✅ |
| llm_rate_limit: structured call (extract_skills) | retry, then result from the fallback model | extract_skills answered by anthropic/claude-haiku-5.5; 2 error, 1 retry, 1 fallback | ✅ |
| llm_rate_limit: chosen and fallback model both rate limited (fake 429) | retry, fallback, then a clear error instead of a crash | RuntimeError (RateLimitError) after openai/gpt-5-mini -> openai/gpt-5-mini -> anthropic/claude-haiku-5.5; 1 retry, 1 fallback | ✅ |

**Result: 7/7 passed**
