"""What loading the card does to the page: the version in the browser's console,
the card's entry in Home Assistant's card picker, a second copy of the card,
and the name of the Lit file it loads."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

from tests import sectograph_card_page as page
from tests.repo import CARD_FILE, REPO_ROOT, read


def test_loading_the_card_shows_its_version_once() -> None:
    """The console names the version once and says nothing else. The version is
    written as the release's tag is (``v1.0.0``), and in a checkout of a
    release it is that release's tag. Sectograph Bold Look, criterion 15: it
    is v1.1.0 or later, and the README names it in its addresses."""
    (loaded,) = page.visit(page.load())
    (line,) = loaded["console"]
    (version,) = re.findall(r"(?<![\w.])v\d+\.\d+\.\d+(?![\w.])", line)
    tags = subprocess.run(
        ["git", "tag", "--points-at", "HEAD"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    assert tags in ([], [version])
    assert [int(n) for n in version[1:].split(".")] >= [1, 1, 0], version
    named = re.findall(rf"/{CARD_FILE}\?v=([\w.]+)", read("README.md"))
    assert named and set(named) == {version}, named


def test_a_second_copy_leaves_the_first_one_working(tmp_path: Path) -> None:
    """A page loads the card a second time from another address when it is
    installed twice or an old resource line stays. The first copy keeps
    working, the card picker lists the card once, and the console says that
    the card is installed twice."""
    for file in REPO_ROOT.glob("*.js"):
        shutil.copy(file, tmp_path)
    _, second, configured = page.visit(
        page.load(),
        page.load(tmp_path),
        page.configure({"entities": ["calendar.fixture"]}),
    )
    assert configured["error"] is None
    assert [card["type"] for card in second["cards"]] == [page.CARD_TAG]
    (line,) = second["console"]
    assert re.search(r"sectograph.*\b(twice|two|already|second)\b", line, re.I)


def test_the_card_picker_lists_the_card() -> None:
    """Loading the card adds it to the list Home Assistant's card picker shows,
    beside the cards that are already there. The picker shows the description
    only of a card that asks for no live preview."""
    other = {"type": "other-card", "name": "Other card"}
    (loaded,) = page.visit(page.load(), cards=[other])
    first, entry = loaded["cards"]
    assert first == other
    assert (entry["type"], entry["name"]) == (page.CARD_TAG, "Sectograph")
    assert entry["description"].strip()
    assert entry.get("preview", False) is False


# The versions of Lit's parts in the Lit file, beside the file's name. A file
# with other versions needs another name.
LIT_FILE = "lit-core-3.3.3.min.js"
LIT_PARTS = {
    "reactiveElement": "2.1.2",
    "litHtml": "3.3.3",
    "litElement": "4.2.2",
}


def test_the_lit_files_name_holds_its_version() -> None:
    """A browser keeps a file by its address, so the name of the Lit file must
    change with the versions its own source declares, of each of its parts."""
    (loaded,) = page.visit(page.load())
    files = [Path.from_uri(url) for url in loaded["modules"]]
    (lit,) = [file for file in files if file.name.startswith("lit")]
    parts = dict(
        re.findall(
            r'\b(\w+)Versions\W+push\("([^"]+)"\)',
            lit.read_text(encoding="utf-8"),
        )
    )
    assert (lit.name, parts) == (LIT_FILE, LIT_PARTS)
    assert f"-{parts['litHtml']}." in lit.name
