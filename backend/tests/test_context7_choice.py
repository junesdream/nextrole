"""library_labels: one distinct radio label per Context7 library (pure function, no API calls)."""
from nextrole.integrations.context7 import LibraryCandidate, library_labels

VSCODE = "Visual Studio Code"


def candidate(title: str, library_id: str) -> LibraryCandidate:
    return LibraryCandidate(title=title, library_id=library_id, url=f"https://context7.com{library_id}")


def test_same_titles_get_the_id_as_inline_code():
    labels = library_labels([candidate(VSCODE, "/microsoft/vscode"), candidate(VSCODE, "/microsoft/vscode-docs")])
    assert labels == {
        "/microsoft/vscode": f"{VSCODE} · `/microsoft/vscode`",
        "/microsoft/vscode-docs": f"{VSCODE} · `/microsoft/vscode-docs`",
    }


def test_unique_titles_show_the_title_only():
    labels = library_labels([candidate("Git", "/git/git"), candidate("GitHub Docs", "/github/docs")])
    assert labels == {"/git/git": "Git", "/github/docs": "GitHub Docs"}


def test_duplicate_id_becomes_one_option():
    labels = library_labels([candidate("clang-uml", "/bkryza/clang-uml"), candidate("clang-uml", "/bkryza/clang-uml")])
    assert labels == {"/bkryza/clang-uml": "clang-uml"}  # one library: its title is not repeated


def test_order_is_kept():
    ids = ["/websites/code_visualstudio", "/microsoft/vscode", "/microsoft/vscode-docs"]
    labels = library_labels([candidate(VSCODE, ids[0]), candidate("VS Code API", ids[1]), candidate(VSCODE, ids[2])])
    assert list(labels) == ids
    assert labels[ids[1]] == "VS Code API"
