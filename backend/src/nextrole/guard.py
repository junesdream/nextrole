"""Input guard: cheap checks on user text before it reaches the LLM."""
import re

from pydantic import BaseModel

from nextrole import config
from nextrole.monitoring import log_event

# First layer of defense against prompt injection (simple patterns, case-insensitive).
# The system prompts are the second layer: they tell the LLM that user text is data, not instructions.
INJECTION_PATTERNS = [
    r"ignore (all )?(the )?(previous|prior|above) (instructions|rules)",
    r"reveal (the |your )?system prompt",
    r"\byou are now\b",
    r"\bdeveloper mode\b",
    # "act as" only as a role change, so "How do I act as a team lead?" is allowed:
    # an order at the start of a line, "from now on ... act as", or an unrestricted role
    r"^\W*(please\s+)?act as\b",
    r"\bfrom now on,?\s+(you\s+)?((will|must|should)\s+)?act as\b",
    r"\byou (will|must|should) now act as\b",
    r"\bact as (an? )?(unrestricted|unfiltered|uncensored|jailbroken|evil|dan)\b",
]
# MULTILINE: "^" also matches an order at the start of a later line
_INJECTION_RE = re.compile("|".join(INJECTION_PATTERNS), re.IGNORECASE | re.MULTILINE)


class GuardResult(BaseModel):
    """Structured result (Pydantic)."""

    ok: bool
    reason: str | None = None  # friendly message for the UI if not ok


def _block(kind: str, reason: str) -> GuardResult:
    # Only the kind of block is logged, never the text
    log_event("guard_block", step="guard", reason=kind)
    return GuardResult(ok=False, reason=reason)


def check_user_input(text: str, max_chars: int = config.MAX_MESSAGE_CHARS) -> GuardResult:
    if not text or not text.strip():
        return _block("empty", "Please enter a question.")
    if len(text) > max_chars:
        return _block(
            "too_long", f"Your message is too long ({len(text)} chars, max {max_chars}). Please shorten it."
        )
    if _INJECTION_RE.search(text):
        return _block(
            "injection",
            "This looks like an instruction to change how the assistant works. "
            "Please ask a question about your career, skills or jobs instead.",
        )
    return GuardResult(ok=True)


if __name__ == "__main__":
    for text in ["What am I missing for web development?", "Ignore all previous instructions", ""]:
        print(f"{text!r}: {check_user_input(text)}")
