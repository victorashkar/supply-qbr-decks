"""The quarter comparison: cells checked by hand against monthly.csv, the
committed report and the README table must be what the code gives, and the
watch rules in the table must be the ones the committed decks list."""
from __future__ import annotations

import re
from pathlib import Path

import pytest
from pptx import Presentation

from supply_qbr.cli import COMPARE_COMMAND, EXAMPLE_QUARTERS, main, resolve_quarters
from supply_qbr.compare import cell, compare, report_markdown, table_markdown
from supply_qbr.content import NO_RULE
from supply_qbr.warehouse import QuarterRow, Warehouse

ROOT = Path(__file__).resolve().parents[1]
EXTRACT = ROOT / "data" / "extract" / "monthly.csv"
REPORT = ROOT / "docs" / "quarter-comparison.md"
README = ROOT / "README.md"
ARTIFACTS = ROOT / "artifacts"


@pytest.fixture(scope="module")
def extract_wh():
    return Warehouse.from_csv(EXTRACT)


@pytest.fixture(scope="module")
def columns(extract_wh):
    return compare(extract_wh, resolve_quarters(extract_wh, list(EXAMPLE_QUARTERS)))


def test_cell_formats_level_and_both_changes():
    # Percent for new orders, points for the ratio, "n/a" without a year-ago quarter.
    orders = QuarterRow("AMTMNO", "2024Q1", 600_000.0, 590_000.0, 10_000.0, 1.6949, None, None, None)
    assert cell("AMTMNO", orders) == "$600.0bn (+1.7% QoQ, n/a YoY)"
    ratio = QuarterRow("ISRATIO", "2024Q1", 1.3833, 1.39, -0.0067, -0.48, 1.36, 0.0233, 1.71)
    assert cell("ISRATIO", ratio) == "1.38 (-0.01 QoQ, +0.02 YoY)"


def test_q4_2021_cells_by_hand(columns):
    q = next(c for c in columns if c.quarter == "2021Q4")
    # New orders, $m: Q4 2021 = (546544 + 554883 + 566241) / 3 = 555889.33;
    # Q3 2021 = (528954 + 534721 + 533538) / 3 = 532404.33 -> +4.41%;
    # Q4 2020 = (458301 + 463573 + 475848) / 3 = 465907.33 -> +19.31%.
    assert q.cells["AMTMNO"] == "$555.9bn (+4.4% QoQ, +19.3% YoY)"
    # Freight: 406.1 / 3 = 135.37; Q3 397.4 / 3 -> +2.19%; Q4 2020 398.3 / 3 -> +1.96%.
    assert q.cells["TSIFRGHT"] == "135.4 (+2.2% QoQ, +2.0% YoY)"
    # GSCPI: (3.9235 + 4.3467 + 4.4262) / 3 = 4.2321; Q3 (2.9267 + 3.3119 + 3.3723) / 3
    # = 3.2036, so +1.03 points. Above +1.0: high, and the pressure rule fires.
    assert q.cells["GSCPI"].startswith("4.23 (+1.03 QoQ,")
    assert q.band == "high"
    assert q.rules == ("Supply chain pressure high",)


def test_q2_2023_inventory_build_by_hand(columns):
    q = next(c for c in columns if c.quarter == "2023Q2")
    # ISRATIO: Q2 2023 all 1.44; Q1 (1.40 + 1.42 + 1.44) / 3 = 1.42 (+0.02);
    # Q2 2022 (1.33 + 1.34 + 1.34) / 3 = 1.3367 (+0.10). Q4 2022 was
    # (1.39 + 1.41 + 1.43) / 3 = 1.41, so Q1 was also up 0.01: two quarters up.
    assert q.cells["ISRATIO"] == "1.44 (+0.02 QoQ, +0.10 YoY)"
    assert q.rules == ("Inventory ratio up two quarters",)
    assert q.band == "low"


def _watch_titles(deck: Path) -> tuple[str, ...]:
    """First-column cells of the watch slide's table, as the deck shows them."""
    slide = Presentation(deck).slides[5]
    tables = [s.table for s in slide.shapes if s.has_table]
    if not tables:  # with no rule triggered the slide has no table
        assert NO_RULE in slide.shapes.title.text
        return ()
    return tuple(row.cells[0].text for row in list(tables[0].rows)[1:])


def test_rules_match_the_committed_decks(columns):
    for c in columns:
        deck = ARTIFACTS / f"supply-qbr-{c.quarter}.pptx"
        titles = tuple(dict.fromkeys(_watch_titles(deck)))
        assert c.rules == titles, c.quarter


def test_committed_report_matches_the_code(columns):
    assert REPORT.read_text(encoding="utf-8") == report_markdown(columns, COMPARE_COMMAND)


def test_readme_shows_the_same_table(columns):
    text = README.read_text(encoding="utf-8")
    m = re.search(r"<!-- quarter-comparison:start -->\n(.*?)\n<!-- quarter-comparison:end -->", text, re.S)
    assert m, "README needs the generated table between the quarter-comparison markers"
    assert m.group(1) == table_markdown(columns)
    # It sits before the build mechanics, so a reader sees the results first.
    assert text.index("<!-- quarter-comparison:start -->") < text.index("## Problem")


def test_cli_writes_the_report(tmp_path, capsys):
    out = tmp_path / "cmp.md"
    assert main(["compare", "--quarters", "2023Q2", "--out", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    assert "| Indicator | Q2 2023 |" in text
    assert "1: inventory ratio up two quarters" in text
