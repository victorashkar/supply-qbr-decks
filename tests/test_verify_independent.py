"""The verifier checks numbers against the data, not only against content.py.

Each test here changes the content objects before rendering, the way a bug
in content.py would: the deck then equals its content exactly, so only a
check that works the numbers out again from the warehouse, the thresholds
or provenance can catch it.

Hand values for 2024 Q4 on synthetic_full.csv (fixtures/README.md, i = 11):
  AMTMNO  610,000 (Q3 600,000; Q4 2023 570,000)
          QoQ 10,000 / 600,000 = 1.67% -> +1.7%; YoY 40,000 / 570,000 = 7.02% -> +7.0%
  ISRATIO 1.28 (Q3 1.30; Q4 2023 1.36): QoQ -0.02, YoY -0.08
  RETAILIRSA 1.30 every quarter: changes 0.00
  TSIFRGHT 135.5 (Q3 135.0; Q4 2023 133.5)
          QoQ 0.5 / 135 = 0.37% -> +0.4%; YoY 2 / 133.5 = 1.50% -> +1.5%
  GSCPI   -1.50 (Q3 0.50; Q4 2023 0.50): QoQ and YoY -2.00
"""

import pytest

from supply_qbr.content import build_content
from supply_qbr.render import render_deck
from supply_qbr.verify import data_figures, independent_cells, verify_deck
from tests.conftest import PROV


def _build(wh, tmp_path, change=None):
    deck = build_content(wh, "2024Q4", PROV)
    if change:
        change(deck)
    path = render_deck(deck, tmp_path / "deck.pptx")
    return verify_deck(path, wh, deck)


def _slide(deck, key):
    return next(s for s in deck.slides if s.key == key)


def test_summary_cells_rebuilt_from_the_warehouse_by_hand(full_wh):
    deck = build_content(full_wh, "2024Q4", PROV)
    table = _slide(deck, "summary").table
    labels = [row[0] for row in table.rows]
    cells = independent_cells(table.header, labels, "summary", full_wh, "2024Q4")
    got = [[cells[(r, c)] for c in (1, 2, 3)] for r in range(1, 6)]
    assert got == [
        ["$610.0bn", "+1.7%", "+7.0%"],
        ["1.28", "-0.02", "-0.08"],
        ["1.30", "0.00", "0.00"],
        ["135.5", "+0.4%", "+1.5%"],
        ["-1.50", "-2.00", "-2.00"],
    ]
    # The rebuilt cells are what content.py put in the table, too.
    assert got == [row[1:] for row in table.rows]


def test_demand_cells_use_the_previous_quarter_column(full_wh):
    deck = build_content(full_wh, "2024Q4", PROV)
    table = _slide(deck, "demand").table
    assert table.header == ["New orders", "Q3 2024", "Q4 2024", "QoQ", "YoY"]
    cells = independent_cells(table.header, ["Total manufacturing"], "demand", full_wh, "2024Q4")
    assert [cells[(1, c)] for c in range(1, 5)] == ["$600.0bn", "$610.0bn", "+1.7%", "+7.0%"]


def test_data_figures_for_new_orders_by_hand(full_wh):
    # Levels of Q4, Q3 and Q4 2023, both changes signed, and their sizes.
    assert data_figures(full_wh, "AMTMNO", "2024Q4") == {
        "$610.0bn", "$600.0bn", "$570.0bn", "+1.7%", "1.7%", "+7.0%", "7.0%",
    }


def test_clean_deck_still_matches_every_figure(full_wh, tmp_path):
    report = _build(full_wh, tmp_path)
    assert report.ok, report.errors
    assert report.matched == report.checked == 167


def test_wrong_kpi_cell_made_by_content_is_caught(full_wh, tmp_path):
    def change(deck):
        # QoQ column filled with the year-on-year change, deck and content alike.
        _slide(deck, "summary").table.rows[0][2] = "+7.0%"

    report = _build(full_wh, tmp_path, change)
    assert not report.ok
    assert report.matched == 166 and report.checked == 167
    assert report.errors == ["slide 1 cell (1,2): '+7.0%' != data '+1.7%'"]


def test_wrong_previous_quarter_level_is_caught(full_wh, tmp_path):
    def change(deck):
        # The freight table's Q3 2024 cell showing Q4 2023 (133.5) instead of 135.0.
        _slide(deck, "freight").table.rows[0][1] = "133.5"

    report = _build(full_wh, tmp_path, change)
    assert report.errors == ["slide 4 cell (1,1): '133.5' != data '135.0'"]


def test_made_up_headline_figure_in_content_is_caught(full_wh, tmp_path):
    def change(deck):
        s = _slide(deck, "demand")
        assert "1.7%" in s.headline
        s.headline = s.headline.replace("1.7%", "2.7%")
        s.figures = ["2.7%" if f == "1.7%" else f for f in s.figures]

    report = _build(full_wh, tmp_path, change)
    assert report.errors == ["slide 2: number '2.7%' is not a value the data gives"]
    assert report.slides[1].matched == report.slides[1].checked - 1


def test_wrong_pressure_count_in_content_is_caught(full_wh, tmp_path):
    # Of the 12 GSCPI quarters, one is above +1.0 (Q2 2022, 1.5) and one
    # below -1.0 (Q4 2024, -1.5). A count of 3 is not in the data.
    def change(deck):
        s = _slide(deck, "pressure")
        s.bullets[1] = s.bullets[1].replace(", 1 averaged above", ", 3 averaged above")
        assert "3 averaged above" in s.bullets[1]
        s.figures.append("3")

    report = _build(full_wh, tmp_path, change)
    assert report.errors == ["slide 5: number '3' is not a value the data gives"]


def test_kpi_column_the_verifier_cannot_read_fails(full_wh, tmp_path):
    def change(deck):
        _slide(deck, "demand").table.header[3] = "Change"

    report = _build(full_wh, tmp_path, change)
    assert report.errors == ["slide 2 cell (1,3): no data value to check '+1.7%' against"]


@pytest.mark.parametrize("key", ["watch", "method"])
def test_slides_without_series_text_accept_only_rule_and_provenance_figures(full_wh, tmp_path, key):
    def change(deck):
        s = _slide(deck, key)
        s.bullets.append("Also 610.0 of something.")
        s.figures.append("610.0")

    report = _build(full_wh, tmp_path, change)
    idx = 6 if key == "watch" else 7
    assert f"slide {idx}: number '610.0' is not a value the data gives" in report.errors
