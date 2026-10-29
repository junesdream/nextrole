"""Text previews for hits and sources (pure functions, no Streamlit)."""
ELLIPSIS = "…"


def shorten_preview(text: str, limit: int) -> tuple[str, bool]:
    """(preview, shortened): text up to the last whole word, plus "…" if it was cut; never longer than limit.

    The "…" counts toward limit, so shortening a preview again leaves it unchanged.
    A single word longer than limit is cut hard, so the preview is never empty.
    """
    if len(text) <= limit:
        return text, False
    cut = limit - len(ELLIPSIS)
    head = text[:cut]
    if not text[cut].isspace():  # the cut falls inside a word: drop that partial word
        words = head.rsplit(None, 1)
        if len(words) == 2:
            head = words[0]
    return head.rstrip() + ELLIPSIS, True
