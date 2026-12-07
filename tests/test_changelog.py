"""CHANGELOG.md keeps the Keep a Changelog layout, its released version matches
the package, and every merged pull request has a line under Unreleased."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

import supply_qbr

ROOT = Path(__file__).resolve().parents[1]
TEXT = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
REPO = "https://github.com/victorashkar/supply-qbr-decks"
FIRST_PR = 21  # issues 1 to 20 were opened first, so pull requests start at 21
KINDS = {"Added", "Changed", "Deprecated", "Removed", "Fixed", "Security"}
VERSION_HEADING = re.compile(r"^## \[(\d+)\.(\d+)\.(\d+)\] - (\d{4}-\d{2}-\d{2})$")


def _sections() -> list[tuple[str, str]]:
    """(heading, body) for every '## ' heading, in file order."""
    parts = re.split(r"^(## .*)$", TEXT, flags=re.M)
    return [(parts[i], parts[i + 1]) for i in range(1, len(parts), 2)]


def _bullets(body: str) -> list[str]:
    """Each '- ' entry with its continuation lines joined into one string."""
    entries: list[str] = []
    for line in body.splitlines():
        if line.startswith("- "):
            entries.append(line[2:])
        elif line.startswith("  ") and entries:
            entries[-1] += " " + line.strip()
    return entries


def _unreleased() -> str:
    heading, body = _sections()[0]
    assert heading == "## [Unreleased]"
    return body


def _pr_numbers(text: str) -> set[int]:
    """Pull request numbers cited in entries (not the link definitions)."""
    return {int(n) for n in re.findall(r"\[#(\d+)\](?!:)", text)}


def test_title_and_format_note():
    assert TEXT.startswith("# Changelog\n")
    assert "[Keep a Changelog](https://keepachangelog.com/en/1.1.0/)" in TEXT


def test_unreleased_first_then_dated_versions_newest_first():
    headings = [h for h, _ in _sections()]
    assert headings[0] == "## [Unreleased]"
    versions = []
    for heading in headings[1:]:
        match = VERSION_HEADING.match(heading)
        assert match, f"not a version heading: {heading!r}"
        versions.append((tuple(int(x) for x in match.groups()[:3]), match.group(4)))
    assert versions, "there should be at least the 0.1.0 heading"
    assert versions == sorted(versions, reverse=True)


def test_foundation_heading_matches_package_version():
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    version = re.search(r'^version = "([^"]+)"$', pyproject, flags=re.M).group(1)
    assert "## [0.1.0] - 2026-12-06" in TEXT
    latest = VERSION_HEADING.match(_sections()[1][0])
    assert ".".join(latest.groups()[:3]) == version
    assert supply_qbr.__version__ == version


def test_subsections_use_keep_a_changelog_kinds():
    kinds = re.findall(r"^### (.*)$", TEXT, flags=re.M)
    assert kinds and set(kinds) <= KINDS


def test_every_unreleased_entry_ends_with_its_pull_request():
    entries = _bullets(_unreleased())
    assert entries
    for entry in entries:
        assert re.search(r"\(\[#\d+\](, \[#\d+\])*\)$", entry), entry


def test_foundation_has_no_pull_request_entries():
    released = "".join(body for _, body in _sections()[1:])
    assert _pr_numbers(released) == set()


def test_pull_requests_listed_without_gaps():
    numbers = _pr_numbers(_unreleased())
    assert min(numbers) == FIRST_PR
    assert numbers == set(range(FIRST_PR, max(numbers) + 1))


def test_every_reference_link_is_defined():
    defined = dict(re.findall(r"^\[([^\]]+)\]: (\S+)$", TEXT, flags=re.M))
    for n in _pr_numbers(_unreleased()):
        assert defined[f"#{n}"] == f"{REPO}/pull/{n}"
    for heading, _ in _sections():
        label = heading[3:].split("]")[0].lstrip("[")
        assert defined[label].startswith(REPO + "/")


def test_every_merged_pull_request_in_git_history_has_a_line():
    """Needs the merge commits; CI's shallow checkout has none, so it skips."""
    try:
        log = subprocess.run(
            ["git", "log", "--first-parent", "--format=%s"],
            cwd=ROOT, capture_output=True, text=True, check=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("git history not available")
    merged = {int(n) for n in re.findall(r"^Merge pull request #(\d+) ", log, flags=re.M)}
    if not merged:
        pytest.skip("no merge commits in this checkout")
    assert merged <= _pr_numbers(_unreleased())


def test_readme_links_the_changelog():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "](CHANGELOG.md)" in readme
