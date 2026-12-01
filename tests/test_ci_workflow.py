"""The CI workflow keeps its Actions-minute limits (triggers, path filters, concurrency, timeout)."""

from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")  # PyYAML is in requirements-dev.txt; skip only where dev deps are not installed

WORKFLOW = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "ci.yml"
IGNORED = ["**/*.md", "docs/**", "LICENSE*", ".gitignore"]


def test_ci_workflow_limits():
    wf = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    on = wf.get("on", wf.get(True))  # YAML 1.1 reads the bare key `on` as boolean True
    assert on["pull_request"] == {"branches": ["main", "dev"], "paths-ignore": IGNORED}
    assert on["push"] == {"branches": ["main"], "paths-ignore": IGNORED}
    assert wf["concurrency"] == {
        "group": "${{ github.workflow }}-${{ github.event.pull_request.number || github.ref }}",
        "cancel-in-progress": True,
    }
    assert wf["permissions"] == {"contents": "read"}
    job = wf["jobs"]["test"]
    assert job["timeout-minutes"] == 8
    assert [s.get("run") for s in job["steps"] if "run" in s] == [
        "pip install -r requirements-dev.txt", "ruff check .", "pytest -q"]
