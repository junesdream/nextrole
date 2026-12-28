"""Tests for the RAG evaluation: test set, cost estimate, confirmation, judge and report (no API calls)."""
import sys
from types import SimpleNamespace

import pandas as pd
import pytest
from ragas import SingleTurnSample

from nextrole import config
from nextrole.evaluation import cost_estimate, rag_eval, rag_report, testset

GENERATOR = "openai/gpt-5-mini"
JUDGE = "anthropic/claude-haiku-5.5"


@pytest.fixture(autouse=True)
def files(tmp_path, monkeypatch):
    """A small CSV; report and test set go to tmp_path, never into docs/."""
    def ads(label, n):
        return [{"esco_label": label, "esco_skills": "SQL, Git", "job_ad": "x" * 2000}] * n

    csv = tmp_path / "jobset_it.csv"
    rows = ads("Software developers", 12) + ads("Unknown testers", 11) + ads("Web technicians", 2)
    pd.DataFrame(rows).to_csv(csv, index=False)
    monkeypatch.setattr(config, "JOBSET_CSV", csv)
    monkeypatch.setattr(rag_report, "REPORT_FILE", tmp_path / "rag-evaluation.md")
    monkeypatch.setattr(rag_eval, "TESTSET_FILE", tmp_path / "rag-testset.json")
    return tmp_path


def row(value: float) -> dict[str, float]:
    return {"hit_rate": value, "latency": 1.0, **{m: value for m in rag_report.METRICS}}


def run_main(monkeypatch, *args: str) -> None:
    monkeypatch.setattr(sys, "argv", ["rag_eval", "--judge", JUDGE, *args])
    rag_eval.main()


def test_testset_has_english_and_german_questions():
    items = testset.build_testset()
    assert [(i["occupation"], i["language"]) for i in items] == [
        ("Software developers", "en"), ("Software developers", "de"),
        ("Unknown testers", "en"),  # no German name; "Web technicians" has too few ads
    ]
    assert items[0]["question"] == "What skills does a software developer need?"
    assert items[1]["question"] == "Welche Skills braucht man als Softwareentwickler?"
    assert set(items[1]["reference_skills"]) == {"SQL", "Git"}


def test_estimate_counts_12_calls_per_question_and_strategy():
    result = cost_estimate.estimate(5, [1000, 3000], 4, GENERATOR, JUDGE)
    assert result.calls == 5 * 2 * 12
    assert result.total == pytest.approx(result.generator_cost + result.judge_cost)
    assert result.generator_cost > 0 and result.judge_cost > 0


@pytest.mark.parametrize("judge, message", [(GENERATOR, "must differ"), ("unknown/model", "No price")])
def test_unusable_judge_stops_before_anything_runs(monkeypatch, judge, message):
    monkeypatch.setattr(rag_eval, "build_testset", lambda: pytest.fail("nothing expected"))
    monkeypatch.setattr(sys, "argv", ["rag_eval", "--judge", judge])
    with pytest.raises(SystemExit, match=message):
        rag_eval.main()


@pytest.mark.parametrize("answer, expected", [("y", True), (" YES ", True), ("", False), ("n", False)])
def test_only_yes_confirms(answer, expected):
    assert cost_estimate.confirm(lambda prompt: answer) is expected


def test_no_terminal_means_no():
    def closed(prompt):
        raise EOFError

    assert cost_estimate.confirm(closed) is False


def test_declined_run_prints_the_cost_and_changes_nothing(monkeypatch, capsys, files):
    monkeypatch.setattr(rag_eval, "confirm", lambda: False)
    monkeypatch.setattr(rag_eval, "run_all", lambda *args: pytest.fail("no paid call expected"))
    run_main(monkeypatch)
    out = capsys.readouterr().out
    assert "Estimated cost: USD" in out and "Aborted" in out
    assert not rag_eval.TESTSET_FILE.exists() and not rag_report.REPORT_FILE.exists()


def test_answers_by_the_generator_scores_by_the_judge(monkeypatch):
    models = []
    monkeypatch.setattr(rag_eval, "get_llm", lambda model=None: models.append(model))
    monkeypatch.setattr(rag_eval, "LangchainLLMWrapper", lambda llm, **kwargs: llm)
    monkeypatch.setattr(rag_eval, "LangchainEmbeddingsWrapper", lambda embeddings: embeddings)
    monkeypatch.setattr(rag_eval.retriever, "get_embeddings", lambda: None)
    monkeypatch.setattr(rag_eval, "evaluate", lambda *args, **kwargs: SimpleNamespace(to_pandas=pd.DataFrame))

    rag_eval.run_strategy("job_postings_full", [], None)
    rag_eval.score([SingleTurnSample(user_input="q")], None, JUDGE)

    assert models == [config.LLM_MODEL, JUDGE]


def test_rows_per_language(monkeypatch):
    items = testset.build_testset()[:2]  # one en, one de
    monkeypatch.setattr(rag_eval, "run_strategy", lambda *args: ([None, None], [True, False], [1.0, 3.0]))
    scores = pd.DataFrame({m: [1.0, 0.5] for m in rag_report.METRICS})
    monkeypatch.setattr(rag_eval, "score", lambda *args: scores)

    rows, by_language = rag_eval.run_all({"A: full ads": ("c", False)}, items, None, JUDGE)

    assert (rows["A: full ads"]["hit_rate"], rows["A: full ads"]["faithfulness"]) == (0.5, 0.75)
    assert by_language["A: full ads (en)"]["faithfulness"] == 1.0
    assert by_language["A: full ads (de)"]["latency"] == 3.0


def test_full_run_keeps_the_decision_and_only_appends_rows(monkeypatch):
    rag_report.REPORT_FILE.write_text("# Old\n\n## Decision\n\n- Use A.\n\n## Limitations\n\n- x\n", encoding="utf-8")
    monkeypatch.setattr(rag_eval, "confirm", lambda: True)
    monkeypatch.setattr(rag_eval, "run_all", lambda strategies, *args: (
        {name: row(0.5) for name in strategies}, {f"{name} (de)": row(0.5) for name in strategies}))

    for _ in range(2):  # the kept section and its note are not duplicated
        run_main(monkeypatch)
    report = rag_report.REPORT_FILE.read_text(encoding="utf-8")
    assert report.count("- Use A.") == 1 and report.count(rag_report.KEPT_NOTE) == 1
    assert f"judge `{JUDGE}`" in report

    run_main(monkeypatch, "--only", "C")
    lines = rag_report.REPORT_FILE.read_text(encoding="utf-8").splitlines()
    for name in ("| C: hybrid full ads |", "| C: hybrid full ads (de) |"):
        assert sum(line.startswith(name) for line in lines) == 1


def test_only_refuses_a_report_of_another_setup(monkeypatch):
    rag_report.REPORT_FILE.write_text("| strategy |\n", encoding="utf-8")
    monkeypatch.setattr(rag_eval, "confirm", lambda: pytest.fail("no question expected"))
    with pytest.raises(SystemExit, match="other questions or models"):
        run_main(monkeypatch, "--only", "C")
