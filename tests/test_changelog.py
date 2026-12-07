"""CHANGELOG.md keeps the Keep a Changelog layout, its latest version matches
the package, and every merged pull request has a line under Unreleased or a
version made from pull requests (1.0.0 onwards; 0.1.0 is the foundation)."""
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


def _version(number: str) -> str:
    for heading, body in _sections():
        if heading.startswith(f"## [{number}] - "):
            return body
    raise AssertionError(f"no {number} heading")


def _entries(body: str) -> list[str]:
    """Bullets under '### ' subsections; a version's summary above them is free text."""
    return _bullets("".join(re.split(r"^(### .*)$", body, flags=re.M)[1:]))


def _from_pull_requests() -> str:
    """Unreleased plus every version after the 0.1.0 foundation."""
    return "".join(body for heading, body in _sections() if "[0.1.0]" not in heading)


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
    assert "## [1.0.0] - 2026-12-06" in TEXT
    latest = VERSION_HEADING.match(_sections()[1][0])
    assert ".".join(latest.groups()[:3]) == version
    assert supply_qbr.__version__ == version


def test_subsections_use_keep_a_changelog_kinds():
    kinds = re.findall(r"^### (.*)$", TEXT, flags=re.M)
    assert kinds and set(kinds) <= KINDS


def test_every_entry_after_the_foundation_ends_with_its_pull_request():
    # Per section, so one section's free-text summary is not read as an entry.
    entries = [e for h, body in _sections() if "[0.1.0]" not in h for e in _entries(body)]
    assert entries
    for entry in entries:
        assert re.search(r"\(\[#\d+\](, \[#\d+\])*\)$", entry), entry


def test_foundation_has_no_pull_request_entries():
    assert _pr_numbers(_version("0.1.0")) == set()


def test_release_1_0_0_holds_every_pull_request_up_to_the_release():
    # Unreleased was emptied into 1.0.0; the release pull request is #40.
    # Lines added since then name later pull requests only.
    assert _pr_numbers(_version("1.0.0")) == set(range(FIRST_PR, 41))
    assert all(n > 40 for n in _pr_numbers(_unreleased()))


def test_release_1_0_0_summary_matches_the_verified_decks():
    # The four committed decks check 167 + 170 + 167 + 167 = 671 figures.
    body = re.sub(r"\s+", " ", _version("1.0.0").split("### ")[0])
    for deck, n in [("Q4 2021", 167), ("Q2 2023", 170), ("Q3 2025", 167), ("Q3 2026", 167)]:
        assert f"{deck} {n} of {n}" in body
    assert 167 + 170 + 167 + 167 == 671
    assert "(671 of 671, 100.0 percent)" in body
    assert "26 of 26 dbt tests passed" in body
    assert "4 of 4 decks verified" in body


def test_pull_requests_listed_without_gaps():
    # Up to the 1.0.0 release every number from 21 was a pull request. Later
    # issues take numbers too (review issue #41 came before its pull request
    # #42), so after the release the numbers only have to be new and rising.
    released = _pr_numbers(_version("1.0.0"))
    assert min(released) == FIRST_PR
    assert released == set(range(FIRST_PR, max(released) + 1))
    later = _pr_numbers(_unreleased())
    assert all(n > max(released) for n in later)


def test_every_reference_link_is_defined():
    defined = dict(re.findall(r"^\[([^\]]+)\]: (\S+)$", TEXT, flags=re.M))
    for n in _pr_numbers(_from_pull_requests()):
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
    assert merged <= _pr_numbers(_from_pull_requests())


def test_readme_links_the_changelog():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "](CHANGELOG.md)" in readme
