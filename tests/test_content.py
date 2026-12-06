"""Slide content on the synthetic fixture; expected values worked out by hand.

Q4 2024 is quarter i = 11, Q3 2024 is i = 10 and Q4 2023 is i = 7.
"""

import pytest

from supply_qbr.content import build_content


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


def test_inventory_chart_has_twelve_quarters_ending_at_report_quarter(deck):
    chart = deck.slides[1].chart
    assert chart.categories[0] == "Q1 2022" and chart.categories[-1] == "Q4 2024"
    assert chart.highlight_index == 11
    total = dict((sid, vals) for sid, _, vals in chart.series)["ISRATIO"]
    assert total[0] == pytest.approx(1.50) and total[-1] == pytest.approx(1.28)


def test_inventory_table_and_year_ago_bullet(deck):
    inv = deck.slides[1]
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
