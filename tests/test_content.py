"""Slide content on the synthetic fixture; expected values worked out by hand.

Q4 2024 is quarter i = 11, Q3 2024 is i = 10 and Q4 2023 is i = 7.
"""

import pytest

from supply_qbr.content import build_content, freight_slide
from supply_qbr.findings import level_change
from supply_qbr.warehouse import QuarterRow


@pytest.fixture(scope="module")
def deck(full_wh):
    return build_content(full_wh, "2024Q4", "2026-12-06")


def test_summary_table_by_hand(deck):
    summary = deck.slides[0]
    assert summary.table.header == ["Indicator", "Q4 2024", "vs Q3 2024", "vs Q4 2023"]
    assert summary.table.rows == [
        # 610,000m = $610.0bn; 10,000 / 600,000 = +1.67%; 40,000 / 570,000 = +7.02%
        ["New orders, manufacturing", "$610.0bn", "+1.7%", "+7.0%"],
        # 1.28 - 1.30 = -0.02 points; 1.28 - 1.36 = -0.08 points
        ["Inventories/sales, all business", "1.28", "-0.02", "-0.08"],
        ["Inventories/sales, retail", "1.30", "0.00", "0.00"],
        # 0.5 / 135.0 = +0.37%; 2.0 / 133.5 = +1.50%
        ["Freight index (TSI)", "135.5", "+0.4%", "+1.5%"],
        # -1.5 - 0.5 = -2.00 points both ways
        ["Supply chain pressure (GSCPI)", "-1.50", "-2.00", "-2.00"],
    ]


def test_summary_headline_and_findings(deck):
    summary = deck.slides[0]
    assert summary.headline == (
        "Q4 2024: new orders up 1.7%, inventory ratio down again to 1.28, "
        "supply chain pressure low at -1.50"
    )
    assert summary.bullets == [
        "Manufacturers' new orders rose 1.7% on the previous quarter in Q4 2024.",
        "The inventories-to-sales ratio fell for a second quarter in a row, "
        "from 1.30 to 1.28 months of sales in Q4 2024.",
        # +0.37% is under the 1 percent threshold.
        "The freight transportation index was roughly flat (+0.4%) on the previous quarter in Q4 2024.",
        "Global supply chain pressure averaged -1.50 standard deviations in Q4 2024, "
        "well below its long-run average.",
    ]


def _slide(deck, key):
    return next(s for s in deck.slides if s.key == key)


def test_slide_order_follows_the_design(deck):
    assert [s.key for s in deck.slides] == ["summary", "demand", "inventory", "freight"]


def test_demand_headline_is_the_orders_finding(deck):
    demand = _slide(deck, "demand")
    # (610,000 - 600,000) / 600,000 = +1.67%, over the 1 percent threshold.
    assert demand.headline == "Manufacturers' new orders rose 1.7% on the previous quarter in Q4 2024."
    assert demand.section == "Demand | Q4 2024"


def test_demand_column_chart_in_billions_by_hand(deck):
    chart = _slide(deck, "demand").chart
    assert chart.kind == "column" and chart.scale == 1000
    assert chart.categories[0] == "Q1 2022" and chart.categories[-1] == "Q4 2024"
    assert chart.highlight_index == 11
    [(sid, _, values)] = chart.series
    assert sid == "AMTMNO"
    # 500,000m + 10,000m * i, shown in $bn: 500.0, 510.0, ..., 610.0
    assert values == pytest.approx([500.0 + 10.0 * i for i in range(12)])


def test_demand_table_and_year_ago_bullet_by_hand(deck):
    demand = _slide(deck, "demand")
    assert demand.table.header == ["New orders", "Q3 2024", "Q4 2024", "QoQ", "YoY"]
    # Q3 2024 = 600,000m, Q4 2024 = 610,000m; YoY 40,000 / 570,000 = +7.02%
    assert demand.table.rows == [["Total manufacturing", "$600.0bn", "$610.0bn", "+1.7%", "+7.0%"]]
    assert demand.bullets[-1] == "A year earlier, in Q4 2023, orders averaged $570.0bn a month."
    assert sorted(demand.figures) == sorted(["1.7%", "$570.0bn", "2026-12-06"])
    assert demand.series_ids == ["AMTMNO"]
    assert "AMTMNO" in demand.source and "Census" in demand.source


def test_inventory_chart_has_twelve_quarters_ending_at_report_quarter(deck):
    chart = _slide(deck, "inventory").chart
    assert chart.kind == "line" and chart.scale == 1
    assert chart.categories[0] == "Q1 2022" and chart.categories[-1] == "Q4 2024"
    assert chart.highlight_index == 11
    total = dict((sid, vals) for sid, _, vals in chart.series)["ISRATIO"]
    assert total[0] == pytest.approx(1.50) and total[-1] == pytest.approx(1.28)


def test_inventory_table_and_year_ago_bullet(deck):
    inv = _slide(deck, "inventory")
    assert inv.table.rows == [
        ["All business", "1.30", "1.28", "-0.02", "-0.08"],
        ["Retail", "1.30", "1.30", "0.00", "0.00"],
    ]
    assert inv.bullets[-1] == "A year earlier the all-business ratio was 1.36."


def test_notes_name_series_and_calculation(deck):
    for slide in deck.slides:
        for sid in slide.series_ids:
            assert sid in slide.notes
        assert "average" in slide.notes


def test_freight_headline_uses_the_one_percent_threshold(deck):
    freight = _slide(deck, "freight")
    # (135.5 - 135.0) / 135.0 = +0.37%, under the 1 percent threshold.
    assert freight.headline == (
        "The freight transportation index was roughly flat (+0.4%) on the previous "
        "quarter in Q4 2024."
    )
    assert freight.section == "Freight | Q4 2024"


def test_freight_line_chart_by_hand(deck):
    chart = _slide(deck, "freight").chart
    assert chart.kind == "line" and chart.scale == 1
    assert chart.categories[0] == "Q1 2022" and chart.categories[-1] == "Q4 2024"
    assert chart.highlight_index == 11
    [(sid, _, values)] = chart.series
    assert sid == "TSIFRGHT"
    # 130 + 0.5 * i: 130.0, 130.5, ..., 135.5
    assert values == pytest.approx([130.0 + 0.5 * i for i in range(12)])


def test_freight_table_and_year_ago_bullet_by_hand(deck):
    freight = _slide(deck, "freight")
    assert freight.table.header == ["Freight index", "Q3 2024", "Q4 2024", "QoQ", "YoY"]
    # QoQ 0.5 / 135.0 = +0.37%; YoY (135.5 - 133.5) / 133.5 = 2.0 / 133.5 = +1.50%
    assert freight.table.rows == [["For-hire freight (TSI)", "135.0", "135.5", "+0.4%", "+1.5%"]]
    assert freight.bullets[-1] == "A year earlier, in Q4 2023, the index averaged 133.5."
    assert sorted(freight.figures) == sorted(["+0.4%", "133.5", "2026-12-06"])
    assert freight.series_ids == ["TSIFRGHT"]
    assert "Transportation Statistics" in freight.source and "TSIFRGHT" in freight.source


def _tsi(quarter, avg, prev, prev_y):
    return QuarterRow(
        "TSIFRGHT", quarter, avg, prev, avg - prev, (avg - prev) / prev * 100,
        prev_y, avg - prev_y, (avg - prev_y) / prev_y * 100,
    )


def test_freight_slide_says_fell_when_the_drop_reaches_one_percent():
    # Hand-built rows: 100.0 -> 98.5 is -1.5% on the quarter, past the threshold;
    # a year earlier 104.0, so YoY (98.5 - 104.0) / 104.0 = -5.29%.
    rows = [_tsi("2026Q2", 100.0, 101.0, 103.0), _tsi("2026Q3", 98.5, 100.0, 104.0)]
    finding = level_change(rows[-1], "The freight transportation index", "freight", "freight")
    slide = freight_slide("2026Q3", {"TSIFRGHT": rows}, finding, "2026-12-06")
    assert finding.rule == "freight_down"
    assert slide.headline == (
        "The freight transportation index fell 1.5% on the previous quarter in Q3 2026."
    )
    assert slide.table.rows == [["For-hire freight (TSI)", "100.0", "98.5", "-1.5%", "-5.3%"]]
    assert slide.bullets[-1] == "A year earlier, in Q3 2025, the index averaged 104.0."
    assert slide.chart.categories == ["Q2 2026", "Q3 2026"] and slide.chart.highlight_index == 1
