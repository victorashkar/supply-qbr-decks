"""Per-user and tool metadata files stay out of the repository.

dbt writes dbt/.user.yml (an anonymous per-user ID) into the profiles folder
on every run, and jobmax_project.json is local tool metadata. Neither is part
of the project, so neither may be tracked and both must be ignored."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LOCAL_ONLY = ["dbt/.user.yml", "jobmax_project.json"]


def _git(*args: str) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    except OSError:
        pytest.skip("git not available")


@pytest.mark.parametrize("path", LOCAL_ONLY)
def test_local_file_is_not_tracked(path):
    result = _git("ls-files", "--error-unmatch", path)
    if "not a git repository" in result.stderr:
        pytest.skip("not a git checkout")
    assert result.returncode != 0, f"{path} is tracked"


@pytest.mark.parametrize("path", LOCAL_ONLY)
def test_local_file_is_ignored(path):
    # --no-index checks the ignore rules even if the file were tracked.
    result = _git("check-ignore", "--no-index", "-q", path)
    if result.returncode == 128:
        pytest.skip("not a git checkout")
    assert result.returncode == 0, f"{path} is not in .gitignore"
