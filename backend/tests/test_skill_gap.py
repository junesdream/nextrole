"""Unit tests for compute_skill_gap (pure Python, no API calls)."""
from nextrole.tools.skill_gap import compute_skill_gap


def test_match_is_case_insensitive():
    gap = compute_skill_gap(["PYTHON"], ["python"], ["Docker"])
    assert gap.have == ["python"]
    assert gap.missing == []


def test_whitespace_is_ignored():
    gap = compute_skill_gap(["  SQL "], ["sql"], [" git"])
    assert gap.have == ["sql"]
    assert gap.optional_missing == ["git"]


def test_skill_in_required_and_optional_appears_once_in_have():
    gap = compute_skill_gap(["Python"], ["python", "docker"], ["Python", "aws"])
    assert gap.have == ["python"]
    assert gap.missing == ["docker"]
    assert gap.optional_missing == ["aws"]


def test_empty_optional_list():
    gap = compute_skill_gap(["python"], ["python", "sql"], [])
    assert gap.have == ["python"]
    assert gap.missing == ["sql"]
    assert gap.optional_missing == []


def test_optional_none_is_treated_as_empty():
    gap = compute_skill_gap(["python"], ["python"])
    assert gap.optional_missing == []


def test_everything_missing():
    gap = compute_skill_gap(["cooking"], ["python", "sql"], ["docker"])
    assert gap.have == []
    assert gap.missing == ["python", "sql"]
    assert gap.optional_missing == ["docker"]


def test_nothing_missing():
    gap = compute_skill_gap(["Python", "SQL", "Docker"], ["python", "sql"], ["docker"])
    assert gap.have == ["python", "sql", "docker"]
    assert gap.missing == []
    assert gap.optional_missing == []


def test_required_order_is_kept():
    # Required skills come sorted by importance, the gap must keep that order
    gap = compute_skill_gap([], ["sql", "python", "git"])
    assert gap.missing == ["sql", "python", "git"]
