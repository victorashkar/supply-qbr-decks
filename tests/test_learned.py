"""The README's "What I learned" and "Next steps" sections must refer to
things that are really in the repository, and the numbers they quote must
come from the committed data and decks.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

import pytest
from lxml import etree
from pptx import Presentation

from supply_qbr import fmt
from supply_qbr.content import change_text
from supply_qbr.template import ACCENT

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")
C = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"


def _section(title: str) -> str:
    return README.split(f"\n## {title}\n", 1)[1].split("\n## ", 1)[0]


def _items(title: str) -> list[str]:
    """Bullets ('- ') or numbered items ('1. ') with their continuation lines joined."""
    items: list[str] = []
    for line in _section(title).splitlines():
        if re.match(r"^(- |\d+\. )", line):
            items.append(line)
        elif line.startswith("  ") and items:
            items[-1] += " " + line.strip()
    return [re.sub(r"\s+", " ", i) for i in items]


def _repo_text() -> str:
    """Everything a backticked name may point at, except the two sections themselves.
    This file is included: the chart test below is what checks `<c:val>` and `<c:dPt>`."""
    readme_rest = README.replace(_section("What I learned"), "").replace(_section("Next steps"), "")
    parts = [readme_rest, (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"),
             (ROOT / "pyproject.toml").read_text(encoding="utf-8")]
    for folder in ("src", "tests", "scripts", "dbt", "docs", "benchmarks"):
        for p in (ROOT / folder).rglob("*"):
            if (p.is_file() and p.suffix in {".py", ".sql", ".md", ".yml"}
                    and "target" not in p.parts):
                parts.append(p.read_text(encoding="utf-8"))
    return "\n".join(parts)


def _is_path(token: str) -> bool:
    return "/" in token or bool(re.search(r"\.(py|md|toml|pptx|csv|json)$", token))


def _path_exists(token: str) -> bool:
    """A repo path, or a bare module or test file name such as `render.py`.
    ppt/... names are folders inside a saved .pptx, checked by the chart test."""
    if token.startswith("ppt/"):
        return True
    return any(list(base.glob(token.rstrip("/"))) for base in (ROOT, ROOT / "src/supply_qbr", ROOT / "tests"))


SECTIONS = ["What I learned", "Next steps"]


def test_sections_come_last_in_order():
    heads = re.findall(r"^## (.+)$", README, re.M)
    assert heads[-3:] == ["Limitations", "What I learned", "Next steps"]
    assert len(_items("What I learned")) == 6
    assert len(_items("Next steps")) == 6


@pytest.mark.parametrize("title", SECTIONS)
def test_every_item_names_a_file_in_the_repo(title):
    for item in _items(title):
        files = [t for t in re.findall(r"`([^`]+)`", item)
                 if _is_path(t) and not t.startswith(("python ", "ppt/"))]
        assert files, f"no file named in: {item[:70]}"
        for f in files:
            assert _path_exists(f), f


@pytest.mark.parametrize("title", SECTIONS)
def test_every_backticked_name_exists(title):
    text = _repo_text()
    tests = "\n".join(p.read_text(encoding="utf-8") for p in (ROOT / "tests").glob("test_*.py"))
    for item in _items(title):
        for token in re.findall(r"`([^`]+)`", item):
            if token.startswith("test_"):
                assert f"def {token}(" in tests, token
            elif token.startswith("python "):
                assert (ROOT / token.split()[1]).exists(), token
            elif _is_path(token):
                assert _path_exists(token), token
            else:
                assert token in text, token


def test_count_of_tamper_tests():
    # Every test that edits a saved deck on purpose is named "..._caught...".
    n = 0
    for name in ("test_render_verify.py", "test_watch.py", "test_method.py"):
        n += len(re.findall(r"^def test_\w*caught\w*\(", (ROOT / "tests" / name).read_text(), re.M))
    assert n == 19
    assert "hold 19 tests that edit a saved deck" in re.sub(r"\s+", " ", _section("What I learned"))


def _gscpi() -> dict[str, float]:
    with (ROOT / "data/extract/monthly.csv").open() as f:
        return {r["month"]: float(r["value"]) for r in csv.DictReader(f) if r["series_id"] == "GSCPI"}


def test_percent_versus_points_by_hand():
    g = _gscpi()
    # Q1 2023: (1.070354732 - 0.236298741 - 1.175079670) / 3 = -0.341023679 / 3 = -0.113674560
    # Q2 2023: (-1.317010517 - 1.563466852 - 1.094159337) / 3 = -3.974636706 / 3 = -1.324878902
    # change -1.211204342 points; as percent -1.211204342 / -0.113674560 = +1065.5%
    q1_23 = (g["2023-01-01"] + g["2023-02-01"] + g["2023-03-01"]) / 3
    q2_23 = (g["2023-04-01"] + g["2023-05-01"] + g["2023-06-01"]) / 3
    assert q1_23 == pytest.approx(-0.113674560)
    assert q2_23 == pytest.approx(-1.324878902)
    assert change_text("GSCPI", None, q2_23 - q1_23) == "-1.21"
    assert fmt.pct(100 * (q2_23 - q1_23) / q1_23) == "+1065.5%"

    # Q3 2025: (0.013905116 - 0.086280655 - 0.027577838) / 3 = -0.099953377 / 3 = -0.033317792
    # Q3 2026: (0.935537454 + 1.254799423 + 1.344682521) / 3 = 3.535019398 / 3 = 1.178339799
    # change +1.211657591 points; as percent 1.211657591 / -0.033317792 = -3636.7%
    q3_25 = (g["2025-07-01"] + g["2025-08-01"] + g["2025-09-01"]) / 3
    q3_26 = (g["2026-07-01"] + g["2026-08-01"] + g["2026-09-01"]) / 3
    assert q3_25 == pytest.approx(-0.033317792)
    assert q3_26 == pytest.approx(1.178339799)
    assert change_text("GSCPI", None, q3_26 - q3_25) == "+1.21"
    assert fmt.pct(100 * (q3_26 - q3_25) / q3_25) == "-3636.7%"

    # The two percent figures the README quotes.
    learned = re.sub(r"\s+", " ", _section("What I learned"))
    assert "+1,065.5%" in learned and "-3,636.7%" in learned


def _pressure(quarter: str):
    return Presentation(ROOT / f"artifacts/supply-qbr-{quarter}.pptx").slides[4]


@pytest.mark.parametrize("quarter, row", [
    ("2023Q2", ["Std. deviations", "-0.11", "-1.32", "-1.21", "-4.22"]),
    ("2026Q3", ["Std. deviations", "1.60", "1.18", "-0.42", "+1.21"]),
])
def test_committed_decks_show_points_for_the_gscpi(quarter, row):
    [table] = [s.table for s in _pressure(quarter).shapes if s.has_table]
    assert [c.text for c in table.rows[1].cells] == row
    assert not any("%" in c.text for c in table.rows[1].cells)


def test_chart_values_and_highlight_are_in_the_chart_xml():
    """What the verifier relies on: the points are cached as <c:val> in the
    chart part, and the highlighted quarter is a <c:dPt> in the accent colour."""
    [chart] = [s.chart for s in _pressure("2026Q3").shapes if s.has_chart]
    xml = etree.fromstring(chart.part.blob)
    first = xml.find(f".//{C}ser")
    val = first.find(f"{C}val")
    # The points point at the embedded workbook and keep a cached copy.
    assert val.find(f"{C}numRef/{C}f").text == "Sheet1!$B$2:$B$13"
    cached = [float(v.text) for v in val.iter(f"{C}v")]
    values = list(chart.plots[0].series[0].values)
    assert cached == values
    assert values[-1] == pytest.approx(1.178339799)
    dpts = first.findall(f"{C}dPt")
    assert [int(d.find(f"{C}idx").get("val")) for d in dpts] == [11]
    assert str(ACCENT) in etree.tostring(dpts[0]).decode()
