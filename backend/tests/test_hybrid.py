"""Unit tests for Reciprocal Rank Fusion and the BM25 tokenizer (no API calls)."""
import pytest

from nextrole.rag.hybrid import rrf_merge, rrf_scores, tokenize

# --- rrf_merge ---

def test_item_in_both_lists_ranks_first():
    # "c" is only 3rd in each list, but appears in both
    merged = rrf_merge([["a", "b", "c"], ["d", "e", "c"]])
    assert merged[0] == "c"


def test_all_items_kept_once():
    merged = rrf_merge([["a", "b"], ["b", "c"]])
    assert sorted(merged) == ["a", "b", "c"]


def test_ties_keep_first_appearance_order():
    # a: 1/61 + 1/62, b: 1/62 + 1/61 -> equal score
    assert rrf_merge([["a", "b"], ["b", "a"]]) == ["a", "b"]


def test_ties_across_lists():
    # x and y are both rank 1 in one list only
    assert rrf_merge([["x"], ["y"]]) == ["x", "y"]


@pytest.mark.parametrize("rankings", [[], [[]], [[], []]])
def test_empty_lists(rankings):
    assert rrf_merge(rankings) == []


def test_one_empty_list():
    assert rrf_merge([["a", "b"], []]) == ["a", "b"]


def test_score_formula():
    scores = rrf_scores([["a", "b"], ["b"]], k=60)
    assert scores["a"] == pytest.approx(1 / 61)
    assert scores["b"] == pytest.approx(1 / 62 + 1 / 61)


def test_duplicate_in_one_list_counts_once():
    scores = rrf_scores([["a", "a", "b"]], k=60)
    assert scores["a"] == pytest.approx(1 / 61)
    assert scores["b"] == pytest.approx(1 / 62)


# --- tokenize ---

def test_tokenize_lowercase_and_split():
    assert tokenize("Python Developer, AWS/Cloud!") == ["python", "developer", "aws", "cloud"]


def test_tokenize_keeps_digits():
    assert tokenize("ISO 27001 and C++") == ["iso", "27001", "and", "c"]


def test_tokenize_empty():
    assert tokenize("") == []
    assert tokenize("  --- ") == []


def test_tokenize_non_ascii_is_separator():
    assert tokenize("Café-Manager") == ["caf", "manager"]
