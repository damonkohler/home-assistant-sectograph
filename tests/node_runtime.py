"""Finds the ``node`` that runs the card's code in the tests."""

from __future__ import annotations

import os
import re
import shutil
from collections.abc import Callable, Mapping
from pathlib import Path

import pytest

NODE_ENV = "NODE"
_NVM_VERSION = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")

# The limit of every contained node run. A run takes under 1 s; the rest is
# room for a machine short of memory, where it can stall for 20 s or more. A
# script that never returns is still stopped.
SPAWN_TIMEOUT_S = 60.0


def _newest_nvm_node(home: Path) -> Path | None:
    """The ``node`` of the newest version installed under ``~/.nvm``."""
    versions = home / ".nvm" / "versions" / "node"
    found: list[tuple[tuple[int, int, int], Path]] = []
    if versions.is_dir():
        for entry in versions.iterdir():
            match = _NVM_VERSION.match(entry.name)
            binary = entry / "bin" / "node"
            if match and binary.is_file() and os.access(binary, os.X_OK):
                major, minor, patch = (int(g) for g in match.groups())
                found.append(((major, minor, patch), binary))
    return max(found)[1] if found else None


def node_binary(
    env: Mapping[str, str] | None = None,
    home: Path | None = None,
    which: Callable[[str], str | None] = shutil.which,
) -> str:
    """The ``node`` to run the card with: ``$NODE``, else ``node`` on
    ``PATH``, else the newest one under ``~/.nvm`` (which a hook's or a bare
    shell's ``PATH`` often lacks)."""
    env = os.environ if env is None else env
    override = env.get(NODE_ENV)
    if override:
        if not (Path(override).is_file() and os.access(override, os.X_OK)):
            pytest.fail(f"${NODE_ENV} is {override!r}, not an executable file")
        return override
    on_path = which("node")
    if on_path is not None:
        return on_path
    nvm = _newest_nvm_node(Path.home() if home is None else home)
    if nvm is not None:
        return str(nvm)
    pytest.fail(
        f"node is not on PATH, ${NODE_ENV} is unset and ~/.nvm holds no "
        "node; these tests run the card's code through node and cannot "
        "be skipped"
    )
