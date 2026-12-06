"""Each rule is triggered with hand-built synthetic quarter rows."""

from supply_qbr.findings import (
    headline,
    inventory_building,
    level_change,
    pressure_level,
    ratio_trend,
)
from supply_qbr.warehouse import QuarterRow


def q(quarter, avg, prev=None, pct=None):
    diff = None if prev is None else avg - prev
    return QuarterRow("X", quarter, avg, prev, diff, pct, None, None, None)


def test_ratio_falling_two_quarters():
    rows = [q("2026Q2", 1.40, 1.45), q("2026Q3", 1.35, 1.40)]
    f = ratio_trend(rows)
    assert f.rule == "ratio_falling_two_quarters"
    assert f.sentence == (
        "The inventories-to-sales ratio fell for a second quarter in a row, "
        "from 1.40 to 1.35 months of sales in Q3 2026."
    )
    assert f.figures == ["1.40", "1.35"]


def test_ratio_flat_below_threshold():
    # Change of 0.003 is under the 0.01 threshold.
    rows = [q("2026Q2", 1.350, 1.387), q("2026Q3", 1.347, 1.350)]
    f = ratio_trend(rows)
    assert f.rule == "ratio_flat"
    assert f.sentence == "The inventories-to-sales ratio held at about 1.35 months of sales in Q3 2026."


def test_inventory_building_warning_fires_only_with_falling_orders():
    ratios = [q("2026Q2", 1.40, 1.38), q("2026Q3", 1.42, 1.40)]
    falling = q("2026Q3", 600000, 612000, pct=-1.96)
    rising = q("2026Q3", 612000, 600000, pct=2.0)
    f = inventory_building(ratios, falling)
    # (600,000 - 612,000) / 612,000 = -1.96% -> "2.0%" after "fell"
    assert f is not None and f.figures == ["2.0%"]
    assert "new orders fell 2.0% on the quarter" in f.sentence
    assert inventory_building(ratios, rising) is None


def test_level_change_threshold_is_one_percent():
    assert level_change(q("2026Q3", 1, 1, pct=0.99), "Freight", "freight").rule == "freight_flat"
    up = level_change(q("2026Q3", 1, 1, pct=1.21), "Orders", "orders")
    assert up.sentence == "Orders rose 1.2% on the previous quarter in Q3 2026."
    flat = level_change(q("2026Q3", 1, 1, pct=-0.4), "Freight", "freight")
    assert flat.sentence == "Freight was roughly flat (-0.4%) on the previous quarter in Q3 2026."


def test_pressure_bands():
    assert pressure_level(q("2026Q3", 1.18)).rule == "gscpi_high"
    assert pressure_level(q("2026Q3", 0.2)).rule == "gscpi_normal"
    low = pressure_level(q("2026Q3", -1.5))
    assert low.rule == "gscpi_low" and low.figures == ["-1.50"]


def test_ratio_without_previous_quarter_does_not_crash():
    f = ratio_trend([q("2026Q3", 1.35)])
    assert f.rule == "ratio_unknown" and f.figures == ["1.35"]


def test_headline_joins_short_clauses_and_keeps_their_figures():
    orders = level_change(q("2026Q3", 1, 1, pct=1.21), "Orders", "orders", "new orders")
    ratio = ratio_trend([q("2026Q2", 1.350, 1.387), q("2026Q3", 1.347, 1.350)])
    gscpi = pressure_level(q("2026Q3", 1.178))
    h = headline("2026Q3", [orders, ratio, gscpi], ("orders", "ratio", "gscpi"))
    assert h.sentence == (
        "Q3 2026: new orders up 1.2%, inventory ratio flat at 1.35, "
        "supply chain pressure high at 1.18"
    )
    assert h.figures == ["1.2%", "1.35", "1.18"]
