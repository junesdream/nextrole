"""Check multi-language search: same question in 5 languages should find the same occupation.

Run: uv run python -m nextrole.evaluation.language_check
"""
from datetime import date

from nextrole import config
from nextrole.rag.query_translation import multi_query_search

EXPECTED_LABEL = "Database designers and administrators"
OUT_FILE = config.PROJECT_ROOT / "docs" / "language-tests.md"

# Same meaning in every supported language
QUESTIONS = {
    "en": "What skills do I need to become a database administrator?",
    "de": "Welche Fähigkeiten brauche ich, um Datenbankadministrator zu werden?",
    "es": "¿Qué habilidades necesito para convertirme en administrador de bases de datos?",
    "it": "Quali competenze mi servono per diventare amministratore di database?",
    "fr": "Quelles compétences dois-je avoir pour devenir administrateur de bases de données ?",
}


def _cell(text: str) -> str:
    # "|" would break the Markdown table
    return text.replace("|", "\\|")


def main() -> None:
    rows = []
    passed = 0
    for lang, question in QUESTIONS.items():
        # multi_query_search runs plan_query and returns the plan
        plan, hits = multi_query_search(config.COLLECTION_JOBS, question, k=3)
        top_label = hits[0][0].metadata["esco_label"] if hits else ""
        ok = plan.language == lang and top_label == EXPECTED_LABEL
        passed += ok

        top3 = "<br>".join(
            f"{doc.metadata['ad_id']}: {doc.metadata['esco_label']}" for doc, _ in hits
        )
        rows.append(
            f"| {lang} | {_cell(question)} | {plan.language} | {_cell(plan.english_query)} "
            f"| {top3} | {'✅' if ok else '❌'} |"
        )
        print(f"[{'PASS' if ok else 'FAIL'}] {lang}: detected={plan.language}, top hit={top_label!r}")

    summary = f"{passed}/{len(QUESTIONS)} passed"
    lines = [
        "# Language tests",
        "",
        (
            "Goal: the same question in all supported languages should be detected correctly "
            f"and find the same occupation (\"{EXPECTED_LABEL}\") in the English knowledge base."
        ),
        f"- Date: {date.today().isoformat()}",
        f"- LLM: `{config.LLM_MODEL}`, embeddings: `{config.EMBEDDING_MODEL}`",
        "- Search: `multi_query_search` on `job_postings`, k=3",
        "- Pass: detected language is correct AND the top hit is the expected occupation",
        "",
        "| language | question | detected | english_query | top 3 hits (ad_id: esco_label) | pass |",
        "|---|---|---|---|---|---|",
        *rows,
        "",
        f"**Result: {summary}**",
        "",
    ]
    OUT_FILE.write_text("\n".join(lines), encoding="utf-8")

    print(f"\n{summary}")
    print(f"Saved to {OUT_FILE}")


if __name__ == "__main__":
    main()
