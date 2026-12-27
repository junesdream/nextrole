"""Evaluate thresholds of the semantic skill matching on the labelled pairs in docs/skill-match-pairs.json.

Run: uv run python -m nextrole.evaluation.skill_match_eval

Needs OPENROUTER_API_KEY (one batched embedding call; a second run is served from the cache).
Writes docs/skill-match-evaluation.md. Set the chosen value in config.SKILL_MATCH_MIN_SIMILARITY.
"""
import json
from datetime import date

from pydantic import BaseModel

from nextrole import config
from nextrole.tools.skill_match import similarities

PAIRS_FILE = config.DOCS_DIR / "skill-match-pairs.json"
REPORT_FILE = config.DOCS_DIR / "skill-match-evaluation.md"
THRESHOLDS = [round(0.30 + 0.05 * i, 2) for i in range(13)]  # 0.30 ... 0.90


class Pair(BaseModel):
    user: str
    required: str
    match: bool  # label: should the user skill count for the required skill?


class Score(BaseModel):
    threshold: float
    true_positive: int
    false_positive: int
    false_negative: int

    @property
    def precision(self) -> float:
        counted = self.true_positive + self.false_positive
        return self.true_positive / counted if counted else 1.0

    @property
    def recall(self) -> float:
        wanted = self.true_positive + self.false_negative
        return self.true_positive / wanted if wanted else 1.0

    @property
    def f1(self) -> float:
        total = self.precision + self.recall
        return 2 * self.precision * self.recall / total if total else 0.0


def load_pairs() -> list[Pair]:
    return [Pair(**item) for item in json.loads(PAIRS_FILE.read_text(encoding="utf-8"))]


def pair_similarities(pairs: list[Pair]) -> list[float]:
    """Similarity of each pair, computed as the app does (all names in one call)."""
    matrix = similarities([p.user for p in pairs], [p.required for p in pairs])
    return [float(matrix[i, i]) for i in range(len(pairs))]


def evaluate(pairs: list[Pair], values: list[float], threshold: float) -> Score:
    counted = [value >= threshold for value in values]
    return Score(
        threshold=threshold,
        true_positive=sum(p.match and c for p, c in zip(pairs, counted, strict=True)),
        false_positive=sum(not p.match and c for p, c in zip(pairs, counted, strict=True)),
        false_negative=sum(p.match and not c for p, c in zip(pairs, counted, strict=True)),
    )


def report(pairs: list[Pair], values: list[float]) -> str:
    current = config.SKILL_MATCH_MIN_SIMILARITY
    scores = [evaluate(pairs, values, t) for t in sorted({*THRESHOLDS, current})]
    best = max(scores, key=lambda s: (s.f1, s.threshold))
    # A wrongly counted skill hides a real gap, so the lowest threshold without one matters too
    safe = next((s for s in scores if s.false_positive == 0), None)

    lines = [
        "# Semantic skill matching: threshold evaluation",
        "",
        f"- Date: {date.today().isoformat()}",
        f"- Embeddings: `{config.EMBEDDING_MODEL}`, cosine similarity",
        f"- Pairs: {sum(p.match for p in pairs)} matching, {sum(not p.match for p in pairs)} non-matching",
        f"- Threshold in config: {current}",
        f"- Best F1: {best.threshold} ({best.f1:.2f})",
        "- Lowest tested threshold without a false match: "
        + (f"{safe.threshold} (recall {safe.recall:.2f})" if safe else "none"),
        "",
        "| threshold | precision | recall | F1 | false matches | missed |",
        "|---|---|---|---|---|---|",
    ]
    lines += [
        f"| {s.threshold}{' (config)' if s.threshold == current else ''} | {s.precision:.2f} | {s.recall:.2f} "
        f"| {s.f1:.2f} | {s.false_positive} | {s.false_negative} |"
        for s in scores
    ]
    lines += ["", "| similarity | user skill | required skill | should match |", "|---|---|---|---|"]
    lines += [
        f"| {value:.3f} | {p.user} | {p.required} | {'yes' if p.match else 'no'} |"
        for value, p in sorted(zip(values, pairs, strict=True), key=lambda item: -item[0])
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    pairs = load_pairs()
    text = report(pairs, pair_similarities(pairs))
    REPORT_FILE.write_text(text, encoding="utf-8")
    print(text)
    print(f"Written to {REPORT_FILE}")


if __name__ == "__main__":
    main()
