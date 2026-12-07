"""The CI badge at the top of the README must point at the workflow that
really exists in .github/workflows, on the main branch, in this repository."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")
REPO = "https://github.com/victorashkar/supply-qbr-decks"
BADGE = re.compile(
    r"^\[!\[(?P<alt>[^\]]+)\]\((?P<image>[^)\s]+)\)\]\((?P<link>[^)\s]+)\)$", re.M
)


def _badges() -> list[re.Match]:
    return list(BADGE.finditer(README))


def test_exactly_one_badge_directly_under_the_title():
    badges = _badges()
    assert len(badges) == 1
    lines = README.splitlines()
    assert lines[0] == "# supply-qbr-decks"
    assert lines[1] == ""
    assert lines[2] == badges[0].group(0)


def test_badge_image_is_the_ci_workflow_on_main():
    badge = _badges()[0]
    assert badge.group("alt") == "CI"
    assert badge.group("image") == f"{REPO}/actions/workflows/ci.yml/badge.svg?branch=main"


def test_badge_links_to_the_runs_on_main():
    assert _badges()[0].group("link") == f"{REPO}/actions/workflows/ci.yml?query=branch%3Amain"


def test_badge_workflow_file_exists_and_runs_on_push_and_pull_request():
    image = _badges()[0].group("image")
    filename = re.search(r"/actions/workflows/([^/]+)/badge\.svg", image).group(1)
    workflow = (ROOT / ".github" / "workflows" / filename).read_text(encoding="utf-8")
    assert re.search(r"^name: CI$", workflow, flags=re.M)
    on_block = workflow.split("\non:\n", 1)[1].split("\njobs:", 1)[0]
    triggers = re.findall(r"^  ([a-z_]+):", on_block, flags=re.M)
    assert triggers == ["push", "pull_request"]
    # No branch filter on push, so a merge to main always produces a run
    # for the badge to show.
    assert "branches" not in on_block


def test_badge_repository_matches_the_git_remote():
    """Skips when there is no origin remote (for example in a source tarball)."""
    try:
        url = subprocess.run(
            ["git", "remote", "get-url", "origin"],
            cwd=ROOT, capture_output=True, text=True, check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("no git origin remote")
    slug = re.sub(r"\.git$", "", url.split("github.com", 1)[-1].lstrip(":/"))
    assert f"https://github.com/{slug}" == REPO
