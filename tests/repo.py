"""Where the repo's files are, and which of them belong to the repo."""

from __future__ import annotations

import subprocess
from functools import cache
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CARD_FILE = "sectograph-card.js"


@cache
def repo_files() -> tuple[str, ...]:
    """The repo's files, as paths from its root: those ``git`` tracks and
    the new ones it does not ignore, as they are in the working copy."""
    listed = subprocess.run(
        ["git", "ls-files", "-z", "-co", "--exclude-standard"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    names = {name for name in listed.split("\0") if name}
    return tuple(sorted(n for n in names if (REPO_ROOT / n).is_file()))


def read(name: str) -> str:
    """The text of the repo's file *name*."""
    return (REPO_ROOT / name).read_text(encoding="utf-8")
