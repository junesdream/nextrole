"""Markdown report of the RAG evaluation (docs/rag-evaluation.md)."""
import math
from datetime import date

from nextrole import config
from nextrole.evaluation.testset import N_REFERENCE_SKILLS

REPORT_FILE = config.DOCS_DIR / "rag-evaluation.md"
METRICS = ["context_precision", "context_recall", "faithfulness", "answer_relevancy"]
LANGUAGE_COLUMN = "strategy (language)"
KEPT_NOTE = "_Kept from an earlier run: check it against the numbers above._"


def fmt(value: float) -> str:
    return "n/a" if math.isnan(value) else f"{value:.2f}"


def table(rows: dict[str, dict], first_column: str = "strategy") -> list[str]:
    lines = [
        f"| {first_column} | hit_rate | {' | '.join(METRICS)} | avg latency |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, r in rows.items():
        metrics = " | ".join(fmt(r[m]) for m in ["hit_rate", *METRICS])
        lines.append(f"| {name} | {metrics} | {r['latency']:.1f} s |")
    return lines


def result_section(rows: dict[str, dict]) -> list[str]:
    """Which strategy wins, per metric and overall (latency: lower is better)."""
    wins = {name: [] for name in rows}
    for m in ["hit_rate", *METRICS]:
        values = {name: r[m] for name, r in rows.items() if not math.isnan(r[m])}
        if not values:
            continue
        best = max(values.values())
        leaders = [name for name, v in values.items() if v == best]
        if len(leaders) == 1:  # ties count for nobody
            wins[leaders[0]].append(m)
    faster = min(rows, key=lambda name: rows[name]["latency"])

    most = max(len(w) for w in wins.values())
    winners = [name for name, w in wins.items() if len(w) == most]
    if len(winners) > 1:
        verdict = "No clear winner: several strategies win on the same number of quality metrics."
    else:
        verdict = f"**{winners[0]}** wins on {most} of {1 + len(METRICS)} quality metrics."
    return [
        verdict,
        "",
        *(f"- {name} is best on: {', '.join(w) or '-'}" for name, w in wins.items()),
        f"- Faster on average: {faster}",
        "",
        ("Why (interpretation): a full ad contains its whole skill list in one document, which helps "
        "context_recall (more required skills in 4 results). Chunks are shorter and more focused, "
        "which helps context_precision but can cut a skill list in half. "
        "The numbers above show which effect is stronger on this data."),
    ]


def setup_line(testset: list[dict], generator: str, judge: str) -> str:
    """What the numbers of a report were measured with; rows of another setup are not comparable."""
    languages = [item.get("language", "en") for item in testset]
    counts = ", ".join(f"{code} {languages.count(code)}" for code in sorted(set(languages)))
    return f"- Setup: {len(testset)} questions ({counts}), generator `{generator}`, judge `{judge}`"


def _kept_decision() -> list[str]:
    """The hand-written "Decision" section of the existing report, so a new run does not delete it."""
    if not REPORT_FILE.exists():
        return []
    text = REPORT_FILE.read_text(encoding="utf-8")
    start = text.find("\n## Decision\n")
    if start < 0:
        return []
    lines = text[start + 1:].split("\n## Limitations", 1)[0].rstrip().splitlines()
    if KEPT_NOTE not in lines:
        lines[1:1] = ["", KEPT_NOTE]
    return [*lines, ""]


def write_report(
    rows: dict[str, dict], language_rows: dict[str, dict], testset: list[dict],
    generator: str, judge: str, totals: dict, k: int,
) -> None:
    lines = [
        "# RAG evaluation: full ads vs. chunks",
        "",
        ("Goal: find out whether retrieval works better with whole job ads (A) or with chunks (B), "
        "and whether hybrid search (C) improves on A, measured with a hit rate and four ragas metrics."),
        "",
        f"- Date: {date.today().isoformat()}",
        setup_line(testset, generator, judge),
        f"- Embeddings: `{config.EMBEDDING_MODEL}`",
        (f"- Retrieval: `multi_query_search`, k={k}; A = `{config.COLLECTION_JOBS_FULL}` (1 ad = 1 document), "
        f"B = `{config.COLLECTION_JOBS}` (chunk size {config.CHUNK_SIZE}, overlap {config.CHUNK_OVERLAP}), "
        f"C = `{config.COLLECTION_JOBS_FULL}` with hybrid search (BM25 + vector, RRF)"),
        f"- Cost of this run: {totals['calls']} LLM calls, USD {totals['cost']:.4f} (embeddings not counted)",
        "",
        "## Test set",
        "",
        (f"{len(testset)} questions, English and German per occupation "
        f"([rag-testset.json](rag-testset.json)). Reference = the top {N_REFERENCE_SKILLS} required skills of the "
        f"occupation (in >= {config.REQUIRED_SKILL_SHARE:.0%} of its ads), taken from the CSV."),
        "",
        "| occupation | ads | language | question |",
        "|---|---|---|---|",
        *(f"| {t['occupation']} | {t['ads']} | {t['language']} | {t['question']} |" for t in testset),
        "",
        "## Metrics",
        "",
        "- **hit_rate**: share of questions where the top result belongs to the target occupation.",
        "- **context_precision**: are the useful contexts ranked at the top? (LLM judge vs. reference)",
        "- **context_recall**: how much of the reference is covered by the retrieved contexts?",
        "- **faithfulness**: share of answer claims supported by the retrieved contexts (no hallucination).",
        "- **answer_relevancy**: how well the answer addresses the question (embedding similarity of generated questions).",
        "- **avg latency**: retrieval (incl. query translation) + answer, per question.",
        "",
        "## Results",
        "",
        *table(rows),
        "",
        "### By question language",
        "",
        *table(language_rows, LANGUAGE_COLUMN),
        "",
        "## Result",
        "",
        *result_section(rows),
        "",
        *_kept_decision(),
        "## Limitations",
        "",
        "- **Synthetic data:** JobSet ads are generated; real ads are longer and less uniform.",
        ("- **LLM judge:** ragas metrics are scored by an LLM (not the one that writes the answers), "
        "so scores can vary between runs."),
        (f"- **Small test set:** {len(testset)} questions; the two languages ask about the same occupations, "
        "so they are not independent samples."),
        ("- **German questions:** the ragas judge prompts and the reference skills are English, so German "
        "scores (especially answer_relevancy) may be lower for this reason alone."),
        ("- **Reference:** ESCO skill names (e.g. \"use query languages\") differ from ad wording, "
        "which lowers context_recall for all strategies."),
        "- **Query variants:** each strategy runs its own query translation, so the search queries can differ slightly.",
        "",
    ]
    REPORT_FILE.write_text("\n".join(lines), encoding="utf-8")


def append_rows(rows: dict[str, dict], first_column: str = "strategy") -> None:
    """Add (or replace) rows in one results table of the existing report; everything else stays."""
    lines = REPORT_FILE.read_text(encoding="utf-8").splitlines()
    header = next(i for i, line in enumerate(lines) if line.startswith(f"| {first_column} |"))
    end = header + 2  # after header and separator line
    while end < len(lines) and lines[end].startswith("|"):
        end += 1
    table_lines = lines[header + 2:end]
    for name, row in zip(rows, table(rows)[2:]):
        table_lines = [line for line in table_lines if not line.startswith(f"| {name} |")]
        table_lines.append(row)
    lines[header + 2:end] = table_lines
    REPORT_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
