"""Unit tests for the cost calculation and usage tracker (no API calls)."""
from uuid import uuid4

import pytest
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, LLMResult

from nextrole.monitoring import UsageTracker, compute_cost


def test_cost_for_one_million_tokens_each():
    # 0.25 (input) + 2.00 (output) USD per 1M tokens
    assert compute_cost("openai/gpt-5-mini", 1_000_000, 1_000_000) == pytest.approx(2.25)


def test_cost_for_typical_call():
    # 2,000 * 0.25 / 1M + 500 * 2.00 / 1M = 0.0005 + 0.001
    assert compute_cost("openai/gpt-5-mini", 2_000, 500) == pytest.approx(0.0015)


def test_cost_for_embeddings_has_no_output_price():
    assert compute_cost("openai/text-embedding-3-small", 1_000_000, 0) == pytest.approx(0.02)


def test_dated_model_name_uses_base_price():
    assert compute_cost("openai/gpt-5-mini-2025-08-07", 1_000_000, 0) == pytest.approx(0.25)


def test_unknown_model_costs_nothing():
    assert compute_cost("unknown/model", 1_000, 1_000) == 0.0


def test_zero_tokens_cost_nothing():
    assert compute_cost("openai/gpt-5-mini", 0, 0) == 0.0


def test_tracker_sums_calls():
    tracker = UsageTracker()
    message = AIMessage(
        content="ok",
        usage_metadata={"input_tokens": 2_000, "output_tokens": 500, "total_tokens": 2_500},
    )
    result = LLMResult(generations=[[ChatGeneration(message=message)]])
    for _ in range(2):
        run_id = uuid4()
        tracker.on_chat_model_start(
            {}, [], run_id=run_id, metadata={"step": "test"},
            invocation_params={"model": "openai/gpt-5-mini"},
        )
        tracker.on_llm_end(result, run_id=run_id)

    totals = tracker.totals()
    assert totals["calls"] == 2
    assert totals["input_tokens"] == 4_000
    assert totals["output_tokens"] == 1_000
    assert totals["cost"] == pytest.approx(0.003)
