"""What an installer copies to Home Assistant, and that the card needs nothing
else."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from tests import sectograph_card_page as page
from tests.repo import CARD_FILE, REPO_ROOT, read, repo_files


def installed_files() -> list[str]:
    """The files Home Assistant's Marketplace and HACS copy from a release
    without attached files: every ``.js`` file in the root, but only the file
    called ``filename`` when ``content_in_root`` is true."""
    hacs = json.loads(read("hacs.json"))
    if hacs.get("content_in_root"):
        return [hacs["filename"]]
    return [n for n in repo_files() if "/" not in n and n.endswith(".js")]


def test_the_installed_files_are_those_the_card_loads(tmp_path: Path) -> None:
    """With only the installed files in a folder, the card loads there, uses
    each of them and takes a configuration."""
    installed = installed_files()
    for name in installed:
        shutil.copy(REPO_ROOT / name, tmp_path)
    loaded, configured = page.visit(
        page.load(tmp_path), page.configure({"entities": ["calendar.fixture"]})
    )
    assert {url.rpartition("/")[2] for url in loaded["modules"]} == set(
        installed
    )
    assert configured["error"] is None
    # A file the card asks for only later would be missing unseen.
    for name in installed:
        assert not re.search(r"\bimport\s*\(", read(name)), name


def test_the_installers_know_the_card_and_its_lowest_home_assistant() -> None:
    """``hacs.json`` names the card, its file and the lowest Home Assistant
    version, below which the installers refuse to install it."""
    hacs = json.loads(read("hacs.json"))
    assert hacs["name"].strip()
    assert hacs["filename"] == CARD_FILE
    assert re.fullmatch(r"20\d\d\.\d{1,2}\.\d+", hacs["homeassistant"])
