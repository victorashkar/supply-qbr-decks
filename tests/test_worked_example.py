"""docs/WORKED_EXAMPLE.md stays true of the data and of the committed deck.

The worked example takes the inventory slide of the Q3 2026 deck (and one
percent change on its demand slide) and works every figure out by hand from
data/extract/monthly.csv. These tests hold the same arithmetic, written out
by hand below, and check it three ways: against monthly.csv, against the
tables printed in the doc, and against the saved deck. The last test makes
the hand edit the doc describes and checks the verifier prints what the doc
quotes.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

import pytest
from pptx import Presentation

from supply_qbr import fmt
from supply_qbr.cli import main
from supply_qbr.findings import THRESHOLDS
from supply_qbr.warehouse import Warehouse

ROOT = Path(__file__).resolve().parent.parent
DOC = ROOT / "docs" / "WORKED_EXAMPLE.md"
EXTRACT = ROOT / "data" / "extract"
DECK = ROOT / "artifacts" / "supply-qbr-2026Q3.pptx"

# Hand-copied from monthly.csv: the three months of each quarter the
# inventory table needs, in month order.
MONTHS = {
    ("ISRATIO", "2025Q3"): (1.42, 1.42, 1.42),
    ("ISRATIO", "2026Q2"): (1.36, 1.34, 1.35),
    ("ISRATIO", "2026Q3"): (1.36, 1.35, 1.33),
    ("RETAILIRSA", "2025Q3"): (1.38, 1.37, 1.38),
    ("RETAILIRSA", "2026Q2"): (1.37, 1.36, 1.36),
    ("RETAILIRSA", "2026Q3"): (1.38, 1.36, 1.35),
    ("AMTMNO", "2025Q3"): (603586.0, 611464.0, 612874.0),
    ("AMTMNO", "2026Q2"): (665895.0, 658836.0, 657790.0),
    ("AMTMNO", "2026Q3"): (662837.0, 665004.0, 678612.0),
}

# Quarter averages worked out by hand:
#   ISRATIO    2025Q3 4.26 / 3 = 1.42      2026Q2 4.05 / 3 = 1.35
#              2026Q3 4.04 / 3 = 1.34667
#   RETAILIRSA 2025Q3 4.13 / 3 = 1.37667   2026Q2 4.09 / 3 = 1.36333
#              2026Q3 4.09 / 3 = 1.36333
#   AMTMNO     2025Q3 1,827,924 / 3 = 609,308.0
#              2026Q2 1,982,521 / 3 = 660,840.33
#              2026Q3 2,006,453 / 3 = 668,817.67
HAND_AVG = {
    ("ISRATIO", "2025Q3"): 1.42,
    ("ISRATIO", "2026Q2"): 1.35,
    ("ISRATIO", "2026Q3"): 4.04 / 3,
    ("RETAILIRSA", "2025Q3"): 4.13 / 3,
    ("RETAILIRSA", "2026Q2"): 4.09 / 3,
    ("RETAILIRSA", "2026Q3"): 4.09 / 3,
    ("AMTMNO", "2025Q3"): 609308.0,
    ("AMTMNO", "2026Q2"): 1982521 / 3,
    ("AMTMNO", "2026Q3"): 2006453 / 3,
}

# The inventory table as the doc says the slide shows it, and the
# unrounded value behind each cell:
#   all business QoQ 1.34667 - 1.35 = -0.00333 -> 0.00 (not -0.00)
#   all business YoY 1.34667 - 1.42 = -0.07333 -> -0.07
#   retail QoQ       1.36333 - 1.36333 = 0     -> 0.00
#   retail YoY       1.36333 - 1.37667 = -0.01333 -> -0.01
INVENTORY_TABLE = [
    ["Ratio", "Q2 2026", "Q3 2026", "QoQ", "YoY"],
    ["All business", "1.35", "1.35", "0.00", "-0.07"],
    ["Retail", "1.36", "1.36", "0.00", "-0.01"],
]

# Demand: QoQ 7,977.33 / 660,840.33 = 1.2071% -> +1.2%;
#         YoY 59,509.67 / 609,308.0 = 9.7668% -> +9.8%.
DEMAND_ROW = ["Total manufacturing", "$660.8bn", "$668.8bn", "+1.2%", "+9.8%"]

QUARTER_MONTHS = {"2025Q3": ("07", "08", "09"), "2026Q2": ("04", "05", "06"),
                  "2026Q3": ("07", "08", "09")}


@pytest.fixture(scope="module")
def extract_wh():
    """One dbt build of the committed extract, shared by the tests below."""
    wh = Warehouse.from_csv(EXTRACT / "monthly.csv")
    yield wh
    wh.con.close()


def _monthly() -> dict[tuple[str, str], float]:
    with open(EXTRACT / "monthly.csv", newline="", encoding="utf-8") as f:
        return {(r["series_id"], r["month"]): float(r["value"]) for r in csv.DictReader(f)}


def _doc() -> str:
    return DOC.read_text(encoding="utf-8")


def _slide(index: int):
    return Presentation(DECK).slides[index]


def _shape_text(slide, name: str) -> str:
    return next(sh.text_frame.text for sh in slide.shapes if sh.name == name)


def _table(slide) -> list[list[str]]:
    table = next(sh.table for sh in slide.shapes if sh.has_table)
    return [[c.text for c in row.cells] for row in table.rows]


def _chart_series(slide) -> dict[str, list[float]]:
    chart = next(sh.chart for sh in slide.shapes if sh.has_chart)
    return {s.name: list(s.values) for s in chart.plots[0].series}


def _doc_chart_table(heading: str) -> list[tuple[str, list[float], float, float]]:
    """Rows of the step 6 table that follows `heading`: quarter, months, sum, average."""
    step6 = _doc().split("## Step 6", 1)[1].split("\n## ", 1)[0]
    block = step6.split(heading, 1)[1].split("\n\n", 2)[1]
    rows = []
    for line in block.splitlines()[2:]:
        quarter, months, total, avg = [c.strip() for c in line.strip("|").split("|")]
        rows.append((quarter, [float(m) for m in months.split(",")], float(total), float(avg)))
    return rows


def test_hand_copied_months_are_the_rows_of_monthly_csv():
    monthly = _monthly()
    for (sid, quarter), values in MONTHS.items():
        year = quarter[:4]
        got = tuple(monthly[(sid, f"{year}-{m}-01")] for m in QUARTER_MONTHS[quarter])
        assert got == values, (sid, quarter)


def test_hand_averages_are_the_mean_of_the_three_months():
    for key, values in MONTHS.items():
        assert sum(values) / 3 == pytest.approx(HAND_AVG[key], abs=1e-9), key


def test_hand_averages_equal_the_dbt_quarterly_table(extract_wh):
    for (sid, quarter), want in HAND_AVG.items():
        (row,) = extract_wh.history(sid, quarter, 1)
        assert row.avg_value == pytest.approx(want, abs=1e-9), (sid, quarter)


def test_rounding_once_gives_the_cells_the_doc_lists():
    isr = {q: HAND_AVG[("ISRATIO", q)] for q in ("2025Q3", "2026Q2", "2026Q3")}
    ret = {q: HAND_AVG[("RETAILIRSA", q)] for q in ("2025Q3", "2026Q2", "2026Q3")}
    rows = [
        ["All business", fmt.ratio(isr["2026Q2"]), fmt.ratio(isr["2026Q3"]),
         fmt.signed(isr["2026Q3"] - isr["2026Q2"], 2), fmt.signed(isr["2026Q3"] - isr["2025Q3"], 2)],
        ["Retail", fmt.ratio(ret["2026Q2"]), fmt.ratio(ret["2026Q3"]),
         fmt.signed(ret["2026Q3"] - ret["2026Q2"], 2), fmt.signed(ret["2026Q3"] - ret["2025Q3"], 2)],
    ]
    assert rows == INVENTORY_TABLE[1:]
    # The doc's warning: subtracting the rounded retail levels gives -0.02,
    # not the -0.01 the slide shows.
    assert fmt.signed(round(ret["2026Q3"], 2) - round(ret["2025Q3"], 2), 2) == "-0.02"


def test_headline_rule_says_held_because_the_move_is_below_the_threshold():
    qoq = HAND_AVG[("ISRATIO", "2026Q3")] - HAND_AVG[("ISRATIO", "2026Q2")]
    assert abs(qoq) < THRESHOLDS["ratio_move"] == 0.01
    orders = HAND_AVG[("AMTMNO", "2026Q3")], HAND_AVG[("AMTMNO", "2026Q2")]
    assert 100 * (orders[0] - orders[1]) / orders[1] >= THRESHOLDS["level_move_pct"] == 1.0


def test_inventory_slide_shows_what_the_doc_says():
    slide = _slide(2)
    assert _table(slide) == INVENTORY_TABLE
    headline = "The inventories-to-sales ratio held at about 1.35 months of sales in Q3 2026."
    assert slide.shapes.title.text == headline
    assert "A year earlier the all-business ratio was 1.42." in _shape_text(slide, "Body")
    assert "retrieved 2026-12-06" in _shape_text(slide, "Source")
    doc = " ".join(_doc().split())
    assert headline in doc.replace("> ", "")
    for row in INVENTORY_TABLE:
        assert "| " + " | ".join(row) + " |" in _doc()


@pytest.mark.parametrize("sid,series", [
    ("ISRATIO", "Inventories/sales, all business"),
    ("RETAILIRSA", "Inventories/sales, retail"),
])
def test_doc_chart_tables_match_the_data_and_the_deck(sid, series):
    rows = _doc_chart_table(f"({sid}):")
    monthly = _monthly()
    points = _chart_series(_slide(2))[series]
    assert [r[0] for r in rows] == [
        "Q4 2023", "Q1 2024", "Q2 2024", "Q3 2024", "Q4 2024", "Q1 2025",
        "Q2 2025", "Q3 2025", "Q4 2025", "Q1 2026", "Q2 2026", "Q3 2026"]
    for (label, months, total, avg), point in zip(rows, points, strict=True):
        q, year = int(label[1]), label[3:]
        got = [monthly[(sid, f"{year}-{3 * (q - 1) + m:02d}-01")] for m in (1, 2, 3)]
        assert got == months, label
        assert sum(months) == pytest.approx(total, abs=1e-9), label
        assert round(total / 3, 4) == avg, label
        assert round(point, 4) == avg, label


def test_demand_slide_shows_the_percent_example():
    slide = _slide(1)
    assert _table(slide)[1] == DEMAND_ROW
    prev, now, year_ago = (HAND_AVG[("AMTMNO", q)] for q in ("2026Q2", "2026Q3", "2025Q3"))
    assert [fmt.usd_bn(prev), fmt.usd_bn(now)] == DEMAND_ROW[1:3]
    assert fmt.pct(100 * (now - prev) / prev) == "+1.2%"
    assert fmt.pct(100 * (now - year_ago) / year_ago) == "+9.8%"
    assert fmt.usd_bn(year_ago) == "$609.3bn"
    assert slide.shapes.title.text == (
        "Manufacturers' new orders rose 1.2% on the previous quarter in Q3 2026.")
    assert '"$660.8bn, $668.8bn, +1.2%, +9.8%"' in _doc()


def test_hand_edit_in_the_doc_is_caught_as_quoted(tmp_path, extract_wh, capsys):
    deck = Presentation(DECK)
    table = next(sh.table for sh in deck.slides[2].shapes if sh.has_table)
    cell = table.cell(1, 3)
    assert cell.text == "0.00"
    cell.text_frame.paragraphs[0].runs[0].text = "-0.01"
    edited = tmp_path / "edited.pptx"
    deck.save(edited)

    db = extract_wh.db_path
    assert main(["verify", str(edited), "--data", str(EXTRACT), "--db", str(db)]) != 0
    out = capsys.readouterr().out
    quoted = re.search(r"```\n(slide 3 inventory: 34 of 35.*?)```", _doc(), re.S).group(1)
    for line in quoted.splitlines():
        if line != "...":
            assert line in out.splitlines(), line


def test_unedited_deck_counts_35_figures_on_the_inventory_slide(extract_wh, capsys):
    db = extract_wh.db_path
    assert main(["verify", str(DECK), "--data", str(EXTRACT), "--db", str(db)]) == 0
    out = capsys.readouterr().out.splitlines()
    line = "slide 3 inventory: 35 of 35 figures (3 text, 8 table cells, 24 chart points)"
    assert line in out and line in _doc()
    assert "verify: 167 of 167 figures match" in out


def test_readme_links_the_worked_example():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "(docs/WORKED_EXAMPLE.md)" in readme
