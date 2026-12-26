"""The checks GitHub runs on every push and pull request."""

from __future__ import annotations

import re
from typing import Any

import pytest
import yaml

from tests.repo import read, repo_files

WORKFLOWS = [n for n in repo_files() if n.startswith(".github/workflows/")]


def steps(workflow: dict[Any, Any]) -> list[dict[str, Any]]:
    return [step for job in workflow["jobs"].values() for step in job["steps"]]


def test_every_change_runs_the_tests_and_the_hacs_validation() -> None:
    """Each push (a tag's too) and each pull request runs the test suite and
    HACS's own check of the repo, on GitHub's machines."""
    workflow = yaml.safe_load(read(".github/workflows/checks.yml"))
    # YAML reads the key ``on`` as true. ``None``: the event has no filter.
    events = workflow[True]
    assert events["push"] is events["pull_request"] is None
    runs = [step.get("run", "") for step in steps(workflow)]
    assert "uv run --no-sync pytest -n auto" in runs
    # Nothing beside the category: ``ignore`` would leave a check out.
    assert [
        step["with"]
        for step in steps(workflow)
        if step.get("uses", "").startswith("hacs/action@")
    ] == [{"category": "plugin"}]
    for job in workflow["jobs"].values():
        assert job["runs-on"].startswith("ubuntu-")


@pytest.mark.parametrize("name", WORKFLOWS)
def test_the_workflows_only_read_and_fail_loudly(name: str) -> None:
    """A workflow may only read the repo, uses actions pinned to a commit, runs
    every step, and marks the commit as failed when a step fails."""
    text = read(name)
    workflow = yaml.safe_load(text)
    assert workflow["permissions"] == {"contents": "read"}
    for job in workflow["jobs"].values():
        assert not {"permissions", "if"} & set(job)
    for step in steps(workflow):
        assert "if" not in step
        # One plain command: with a second one its exit code could get lost.
        assert not re.search(r"[|;&\n]", step.get("run", "")), step["run"]
        if "uses" in step:
            assert re.search(r"@[0-9a-f]{40}$", step["uses"]), step["uses"]
    assert "continue-on-error" not in text
