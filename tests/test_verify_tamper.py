"""Tamper tests: break content generation itself, then verify the saved deck.

test_verify_independent.py edits the finished content objects. Here the
fault is put earlier, where a real bug would sit: in the rows content.py
reads (a query that returns the wrong column, the wrong series or a wrong
value) or in content.py's own lookup tables. content.py then builds a deck
that is consistent with itself, render.py draws it, and verify_deck gets
the real warehouse. Only checks that work the numbers out again from DuckDB
can fail such a deck.

The last two tests pin what the checks do not catch, so the README and
docs/HOW_IT_WORKS.md can say so plainly: a text number is checked as a
member of the set of true values, not as the value its sentence names, and
rounding goes through fmt.py on both sides.

Hand values for 2024 Q4 on synthetic_full.csv (fixtures/README.md, i = 11):
  AMTMNO     610,000 (Q3 600,000; Q4 2023 570,000)
             QoQ 10,000 / 600,000 = 1.67% -> +1.7%; YoY 40,000 / 570,000 = 7.02% -> +7.0%
  ISRATIO    1.28 (Q3 1.30; Q4 2023 1.36): QoQ -0.02, YoY -0.08
  RETAILIRSA 1.30 every quarter: changes 0.00
  TSIFRGHT   135.5 (Q3 135.0; Q4 2023 133.5)
             QoQ 0.5 / 135 = 0.37% -> +0.4%; YoY 2 / 133.5 = 1.50% -> +1.5%
"""

import math
from dataclasses import replace

import pytest

from supply_qbr import content as content_mod
from supply_qbr import fmt
from supply_qbr.content import build_content
from supply_qbr.render import render_deck
from supply_qbr.verify import independent_cells, verify_deck
from tests.conftest import PROV


class TamperedWarehouse:
    """The real warehouse, except that history() passes its rows through
    `change(series_id, rows)` first. Only content generation sees it."""

    def __init__(self, wh, change):
        self._wh = wh
        self._change = change

    def history(self, series_id, end_quarter, n):
        return self._change(series_id, list(self._wh.history(series_id, end_quarter, n)))

    def __getattr__(self, name):
        return getattr(self._wh, name)


def _build_and_verify(wh, tmp_path, change=None):
    source = TamperedWarehouse(wh, change) if change else wh
    deck = build_content(source, "2024Q4", PROV)
    path = render_deck(deck, tmp_path / "deck.pptx")
    return deck, verify_deck(path, wh, deck)


def _slide(deck, key):
    return next(s for s in deck.slides if s.key == key)


def swap_qoq_and_yoy(series_id, rows):
    # The query reads the year-on-year columns into the quarter-on-quarter
    # fields and the other way round.
    return [
        replace(r, qoq_diff=r.yoy_diff, qoq_pct=r.yoy_pct, yoy_diff=r.qoq_diff, yoy_pct=r.qoq_pct)
        for r in rows
    ]


def test_untampered_build_passes(full_wh, tmp_path):
    _, report = _build_and_verify(full_wh, tmp_path)
    assert report.ok, report.errors
    assert report.matched == report.checked == 167


def test_swapped_change_columns_fail_every_kpi_change_cell(full_wh, tmp_path):
    deck, report = _build_and_verify(full_wh, tmp_path, swap_qoq_and_yoy)
    # The deck agrees with its content: the faults are found only by the
    # cells rebuilt from DuckDB. RETAILIRSA (0.00 both ways) and GSCPI
    # (-2.00 both ways) look the same swapped, so 12 cells fail, not 20.
    assert not report.ok
    assert report.checked == 167 and report.matched == 155
    assert report.errors == [
        "slide 1 cell (1,2): '+7.0%' != data '+1.7%'",
        "slide 1 cell (1,3): '+1.7%' != data '+7.0%'",
        "slide 1 cell (2,2): '-0.08' != data '-0.02'",
        "slide 1 cell (2,3): '-0.02' != data '-0.08'",
        "slide 1 cell (4,2): '+1.5%' != data '+0.4%'",
        "slide 1 cell (4,3): '+0.4%' != data '+1.5%'",
        "slide 2 cell (1,3): '+7.0%' != data '+1.7%'",
        "slide 2 cell (1,4): '+1.7%' != data '+7.0%'",
        "slide 3 cell (1,3): '-0.08' != data '-0.02'",
        "slide 3 cell (1,4): '-0.02' != data '-0.08'",
        "slide 4 cell (1,3): '+1.5%' != data '+0.4%'",
        "slide 4 cell (1,4): '+0.4%' != data '+1.5%'",
    ]


def test_wrong_new_orders_value_fails_text_cells_and_chart(full_wh, tmp_path):
    # Q4 new orders come back $10bn too high, with changes worked out from it:
    # 620,000: QoQ 20,000 / 600,000 = 3.33% -> +3.3%; YoY 50,000 / 570,000 = 8.77% -> +8.8%.
    def change(series_id, rows):
        if series_id == "AMTMNO":
            r = rows[-1]
            v = r.avg_value + 10_000
            rows[-1] = replace(
                r,
                avg_value=v,
                qoq_diff=v - r.prev_q_value,
                qoq_pct=100 * (v - r.prev_q_value) / r.prev_q_value,
                yoy_diff=v - r.prev_y_value,
                yoy_pct=100 * (v - r.prev_y_value) / r.prev_y_value,
            )
        return rows

    deck, report = _build_and_verify(full_wh, tmp_path, change)
    assert _slide(deck, "demand").headline.startswith("Manufacturers' new orders rose 3.3%")
    assert report.errors == [
        # Summary headline and first bullet, then the demand headline.
        "slide 1: number '3.3%' is not a value the data gives",
        "slide 1: number '3.3%' is not a value the data gives",
        "slide 1 cell (1,1): '$620.0bn' != data '$610.0bn'",
        "slide 1 cell (1,2): '+3.3%' != data '+1.7%'",
        "slide 1 cell (1,3): '+8.8%' != data '+7.0%'",
        "slide 2: number '3.3%' is not a value the data gives",
        "slide 2 cell (1,2): '$620.0bn' != data '$610.0bn'",
        "slide 2 cell (1,3): '+3.3%' != data '+1.7%'",
        "slide 2 cell (1,4): '+8.8%' != data '+7.0%'",
        "slide 2 AMTMNO point 11: 620.0 != 610.0",
    ]
    assert report.checked == 167 and report.matched == 157


def test_wrong_freight_level_alone_fails_cells_and_chart(full_wh, tmp_path):
    # Only the Q4 level is off (135.5 -> 137.5); the change columns are
    # untouched, so the text, which quotes changes, still matches.
    def change(series_id, rows):
        if series_id == "TSIFRGHT":
            rows[-1] = replace(rows[-1], avg_value=rows[-1].avg_value + 2.0)
        return rows

    _, report = _build_and_verify(full_wh, tmp_path, change)
    assert report.errors == [
        "slide 1 cell (4,1): '137.5' != data '135.5'",
        "slide 4 cell (1,2): '137.5' != data '135.5'",
        "slide 4 TSIFRGHT point 11: 137.5 != 135.5",
    ]


def test_wrong_series_rows_fail_cells_and_chart_points(full_wh, tmp_path):
    # The retail ratio query returns the all-business ratio's rows.
    def change(series_id, rows):
        if series_id == "RETAILIRSA":
            return [replace(r, series_id="RETAILIRSA") for r in full_wh.history("ISRATIO", "2024Q4", len(rows))]
        return rows

    _, report = _build_and_verify(full_wh, tmp_path, change)
    cells = [e for e in report.errors if " cell " in e]
    points = [e for e in report.errors if " point " in e]
    assert cells == [
        "slide 1 cell (3,1): '1.28' != data '1.30'",
        "slide 1 cell (3,2): '-0.02' != data '0.00'",
        "slide 1 cell (3,3): '-0.08' != data '0.00'",
        "slide 3 cell (2,2): '1.28' != data '1.30'",
        "slide 3 cell (2,3): '-0.02' != data '0.00'",
        "slide 3 cell (2,4): '-0.08' != data '0.00'",
    ]
    # ISRATIO is 1.50 - 0.02 i; it equals retail's 1.30 only at i = 10
    # (Q3 2024), so 11 of the 12 retail points fail.
    assert len(points) == 11
    assert all(p.startswith("slide 3 RETAILIRSA point ") for p in points)
    assert not any(p.startswith("slide 3 RETAILIRSA point 10:") for p in points)
    assert points[0] == "slide 3 RETAILIRSA point 0: 1.5 != 1.3"
    assert len(report.errors) == 17


def test_swapped_row_labels_in_content_fail_the_rows(full_wh, tmp_path, monkeypatch):
    # content.py's label table names the two ratios the wrong way round, so
    # each summary row carries the other ratio's numbers under its name.
    names = dict(content_mod.SHORT_NAMES)
    names["ISRATIO"], names["RETAILIRSA"] = names["RETAILIRSA"], names["ISRATIO"]
    monkeypatch.setattr(content_mod, "SHORT_NAMES", names)

    _, report = _build_and_verify(full_wh, tmp_path)
    summary = [e for e in report.errors if e.startswith("slide 1 cell")]
    assert summary == [
        "slide 1 cell (2,1): '1.28' != data '1.30'",
        "slide 1 cell (2,2): '-0.02' != data '0.00'",
        "slide 1 cell (2,3): '-0.08' != data '0.00'",
        "slide 1 cell (3,1): '1.30' != data '1.28'",
        "slide 1 cell (3,2): '0.00' != data '-0.02'",
        "slide 1 cell (3,3): '0.00' != data '-0.08'",
    ]
    assert not report.ok


# --- What the checks do not catch -------------------------------------------


def test_text_number_in_the_wrong_sentence_is_not_caught_by_the_text_check(full_wh, tmp_path):
    # With the change columns swapped, the demand headline says orders rose
    # 7.0% "on the previous quarter"; 7.0% is the year-on-year change. It is
    # a true number for the slide's series, so the text check accepts it.
    # The deck still fails, but only because its tables show the same swap.
    deck, report = _build_and_verify(full_wh, tmp_path, swap_qoq_and_yoy)
    assert _slide(deck, "demand").headline == (
        "Manufacturers' new orders rose 7.0% on the previous quarter in Q4 2024."
    )
    assert not any("is not a value the data gives" in e for e in report.errors)
    assert all(" cell " in e for e in report.errors)


def test_rounding_bug_in_fmt_is_not_caught(full_wh, tmp_path, monkeypatch):
    # Content and verifier both format through fmt.py, so a fault there is
    # on both sides. Percent changes cut off after one decimal instead of
    # rounded: 1.667 -> +1.6% (true +1.7%), 7.018 -> +7.0%, 0.370 -> +0.3%
    # (true +0.4%), 1.498 -> +1.4% (true +1.5%).
    monkeypatch.setattr(fmt, "pct", lambda v: f"{math.trunc(v * 10) / 10:+.1f}%")
    deck, report = _build_and_verify(full_wh, tmp_path)
    rows = _slide(deck, "summary").table.rows
    assert [rows[0][2:], rows[3][2:]] == [["+1.6%", "+7.0%"], ["+0.3%", "+1.4%"]]
    assert report.ok, report.errors


@pytest.mark.parametrize("key", ["summary", "demand", "inventory", "freight", "pressure"])
def test_every_kpi_slide_has_cells_rebuilt_from_data(full_wh, tmp_path, key):
    # Guard for the tests above: a tamper is caught on a KPI table only if
    # verify rebuilt at least one of its cells from the warehouse.
    deck = build_content(full_wh, "2024Q4", PROV)
    table = _slide(deck, key).table
    cells = independent_cells(table.header, [r[0] for r in table.rows], key, full_wh, "2024Q4")
    numeric = {
        (r, c)
        for r, row in enumerate(table.rows, start=1)
        for c, cell in enumerate(row)
        if c > 0 and any(ch.isdigit() for ch in cell)
    }
    assert numeric and numeric <= set(cells)
