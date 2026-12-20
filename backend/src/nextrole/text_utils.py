"""Text helpers shared by tools, pipeline and UI: previews, HTML to text, skill lists (no Streamlit)."""
import re
from html.parser import HTMLParser
from typing import ClassVar

import pandas as pd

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


class _TextExtractor(HTMLParser):
    BLOCK_TAGS: ClassVar[frozenset[str]] = frozenset(
        {"p", "br", "li", "ul", "ol", "div", "tr", "h1", "h2", "h3", "h4", "h5", "h6"}
    )
    SKIP_TAGS: ClassVar[frozenset[str]] = frozenset({"script", "style"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)  # &amp; -> &
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in self.SKIP_TAGS:
            self._skip += 1
        elif tag in self.BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.SKIP_TAGS:
            self._skip = max(0, self._skip - 1)
        elif tag in self.BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            # Newlines in HTML source are just spaces; only block tags start a new line
            self.parts.append(re.sub(r"\s+", " ", data))


def strip_html(html: str | None) -> str:
    """Plain text: tags removed, entities decoded, one line per block, no empty lines."""
    parser = _TextExtractor()
    parser.feed(html or "")
    parser.close()
    lines = (re.sub(r"\s+", " ", line).strip() for line in "".join(parser.parts).splitlines())
    return "\n".join(line for line in lines if line)


def parse_skills(value) -> list[str]:
    """esco_skills is one comma-separated string, e.g. 'Python, database, Scala'."""
    if pd.isna(value):
        return []
    return [s.strip() for s in str(value).split(",") if s.strip()]
