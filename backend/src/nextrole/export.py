"""Export chat history and learning plan (JSON, Markdown, CSV, PDF)."""
import csv
import io
import json
from datetime import date

from fpdf import FPDF

from nextrole import config
from nextrole.analysis import AnalysisResult
from nextrole.tools.learning_plan import LearningPlan, evidence_text, step_deliverables
from nextrole.tools.occupation import match_hits

ROLE_NAMES = {"user": "You", "assistant": "NextRole"}

# PDF core fonts only support Latin-1; map common LLM characters first
_PDF_REPLACEMENTS = {"–": "-", "—": "-", "“": '"', "”": '"', "‘": "'", "’": "'", "…": "...", "→": "->", "•": "-"}


def _today() -> str:
    return date.today().isoformat()


def chat_to_json(messages: list[dict], target_role: str) -> str:
    data = {"date": _today(), "target_role": target_role, "messages": messages}
    return json.dumps(data, ensure_ascii=False, indent=2)


def chat_to_markdown(messages: list[dict], target_role: str) -> str:
    lines = ["# NextRole chat", "", f"- Date: {_today()}", f"- Target role: {target_role}", ""]
    for m in messages:
        lines += [f"## {ROLE_NAMES.get(m['role'], m['role'])}", "", m["content"], ""]
        tools = [call["name"] for call in m.get("tool_calls", [])]
        if tools:
            lines += [f"_Tools used: {', '.join(tools)}_", ""]
    return "\n".join(lines)


def plan_to_json(plan: LearningPlan, analysis: AnalysisResult) -> str:
    data = {
        "date": _today(),
        "target_role": analysis.target_role,
        "occupation": analysis.occupation.occupation,
        **plan.model_dump(),
    }
    for step, dumped in zip(plan.steps, data["steps"]):
        dumped["deliverables"] = step_deliverables(step)  # also for plans cached before the field existed
    return json.dumps(data, ensure_ascii=False, indent=2)


def plan_to_csv(plan: LearningPlan, target_role: str) -> str:
    """One row per step; date and target role repeated in every row."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        ["date", "target_role", "step", "skill", "why", "action", "deliverables", "duration_weeks", "evidence_ad_ids",
         "resources"]
    )
    for i, step in enumerate(plan.steps, 1):
        writer.writerow([
            _today(),
            target_role,
            i,
            step.skill,
            step.why,
            step.action,
            ";".join(step_deliverables(step)),
            step.duration_weeks,
            ";".join(str(a) for a in step.evidence_ad_ids),
            ";".join(f"{r['title']} <{r['url']}>" for r in step.resources),
        ])
    return buffer.getvalue()


def _latin1(text: str) -> str:
    for old, new in _PDF_REPLACEMENTS.items():
        text = text.replace(old, new)
    # Anything else outside Latin-1 (e.g. emoji) becomes "?"
    return text.encode("latin-1", errors="replace").decode("latin-1")


def plan_to_pdf(plan: LearningPlan, analysis: AnalysisResult) -> bytes:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    def heading(text: str, size: int) -> None:
        pdf.set_font("Helvetica", "B", size)
        pdf.multi_cell(0, size * 0.6, _latin1(text), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)

    def paragraph(text: str, style: str = "") -> None:
        pdf.set_font("Helvetica", style, 10)
        pdf.multi_cell(0, 5, _latin1(text), new_x="LMARGIN", new_y="NEXT")

    heading("NextRole learning plan", 18)
    paragraph(f"Date: {_today()}")
    paragraph(f"Target role: {analysis.target_role}")
    paragraph(
        f"Matched occupation: {analysis.occupation.occupation} "
        f"(occupation match {analysis.occupation.match_score:.0%}: {match_hits(analysis.occupation)})"
    )
    pdf.ln(4)
    paragraph(plan.summary)
    pdf.ln(4)

    heading("Steps", 14)
    for i, step in enumerate(plan.steps, 1):
        unit = "week" if step.duration_weeks == 1 else "weeks"
        paragraph(f"{i}. {step.skill} ({step.duration_weeks} {unit})", "B")
        paragraph(f"Why: {step.why}")
        paragraph(f"Action: {step.action}")
        deliverables = step_deliverables(step)
        if deliverables:
            paragraph("Deliverables:")
            for item in deliverables:
                paragraph(f"- {item}")
        paragraph(f"Evidence: {evidence_text(step)}", "I")
        for ad in getattr(step, "evidence_ads", []):
            paragraph(f'Ad {ad.ad_id}: "{ad.quote}"', "I")
        for r in step.resources:
            paragraph(f"Resource: {r['title']} ({r['url']})")
        pdf.ln(3)

    if analysis.jobs.hits:
        heading("Sources", 14)
    for h in analysis.jobs.hits:
        # Cited ads have no score (analyses saved earlier do)
        score = "" if h.score is None else f" ({config.SCORE_LABEL} {h.score:.3f})"
        paragraph(f"Ad {h.ad_id} - {h.esco_label}{score}", "B")
        paragraph(h.snippet)
        pdf.ln(2)

    pdf.ln(4)
    paragraph("Based on synthetic job ads (JobSet). For career orientation only.", "I")
    return bytes(pdf.output())
