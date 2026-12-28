"""Estimated cost of a RAG evaluation run, shown before anything is paid for."""
from collections.abc import Callable

from pydantic import BaseModel

from nextrole import config

CHARS_PER_TOKEN = 4


class Estimate(BaseModel):
    calls: int
    generator_cost: float
    judge_cost: float

    @property
    def total(self) -> float:
        return self.generator_cost + self.judge_cost


def calls_per_question(context_tokens: float, k: int) -> dict[str, list[tuple[float, float]]]:
    """(input, output) tokens of every LLM call for one question and one strategy.

    Rough values (output includes reasoning tokens), chosen so that a gpt-5-mini run comes out close
    to the one of 2026-10-22 (USD 0.26 for 16 answers, 12 calls each).
    """
    return {
        "generator": [(300, 700), (150 + context_tokens, 1000)],  # query translation, answer
        "judge": [
            *[(900 + context_tokens / k, 250)] * k,  # context_precision: one call per context
            (900 + context_tokens, 700),             # context_recall
            (1400, 600),                             # faithfulness: statements
            (900 + context_tokens, 900),             # faithfulness: verdicts
            *[(700, 200)] * 3,                       # answer_relevancy: 3 generated questions
        ],
    }


def check_models(generator: str, judge: str) -> None:
    """Stop before anything runs if the judge is the generator or has no known price."""
    if judge == generator:
        raise SystemExit(f"The judge model must differ from the generator ({generator}). Use --judge.")
    for model in (generator, judge):
        if model not in config.PRICES_PER_1M:
            raise SystemExit(f"No price for {model}: add it to config.PRICES_PER_1M, so the cost can be estimated.")


def _cost(model: str, calls: list[tuple[float, float]]) -> float:
    prices = config.PRICES_PER_1M[model]
    return sum(i * prices["input"] + o * prices["output"] for i, o in calls) / 1_000_000


def estimate(n_questions: int, context_tokens: list[float], k: int, generator: str, judge: str) -> Estimate:
    """context_tokens: size of the retrieved context, one entry per strategy."""
    calls, generator_cost, judge_cost = 0, 0.0, 0.0
    for tokens in context_tokens:
        per_question = calls_per_question(tokens, k)
        calls += n_questions * sum(len(c) for c in per_question.values())
        generator_cost += n_questions * _cost(generator, per_question["generator"])
        judge_cost += n_questions * _cost(judge, per_question["judge"])
    return Estimate(calls=calls, generator_cost=generator_cost, judge_cost=judge_cost)


def describe(result: Estimate, n_questions: int, n_strategies: int, generator: str, judge: str) -> str:
    return "\n".join([
        f"{n_questions} questions x {n_strategies} strategies, about {result.calls} LLM calls",
        f"  generator {generator}: USD {result.generator_cost:.2f}",
        f"  judge     {judge}: USD {result.judge_cost:.2f}",
        f"Estimated cost: USD {result.total:.2f} (rough; retries and embeddings are not included)",
    ])


def confirm(ask: Callable[[str], str] = input) -> bool:
    """Only an explicit yes starts the run; without a terminal the answer is no."""
    try:
        return ask("Run now? [y/N] ").strip().lower() in {"y", "yes"}
    except EOFError:
        return False
