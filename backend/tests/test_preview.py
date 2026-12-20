"""shorten_preview: hit and source previews end at a whole word with "…" (pure function, no API calls)."""
from nextrole.text_utils import shorten_preview


def test_short_text_is_unchanged():
    assert shorten_preview("Python and SQL", 300) == ("Python and SQL", False)


def test_text_exactly_at_limit_is_unchanged():
    assert shorten_preview("Python", 6) == ("Python", False)


def test_long_text_is_cut_at_word_boundary_with_ellipsis():
    # the cut (limit 15 minus 1 for "…") falls inside "developer": the partial word is dropped
    assert shorten_preview("Junior web developer with Python", 15) == ("Junior web…", True)


def test_cut_on_a_space_keeps_the_last_whole_word():
    assert shorten_preview("Junior web developer with Python", 11) == ("Junior web…", True)


def test_single_long_word_is_cut_hard():
    assert shorten_preview("Softwareentwicklung", 9) == ("Software…", True)


def test_preview_fits_the_limit_and_is_stable():
    # job_search shortens snippets, the chat shortens them again: the second call must not change them
    text = "word " * 100
    preview, shortened = shorten_preview(text, 300)
    assert shortened and len(preview) <= 300
    assert shorten_preview(preview, 300) == (preview, False)
