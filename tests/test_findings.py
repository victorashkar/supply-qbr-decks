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


# --- Watch rules: one fixture that triggers each rule and one that does not.


def s(series_id, quarter, avg, prev=None, pct=None):
    diff = None if prev is None else avg - prev
    return QuarterRow(series_id, quarter, avg, prev, diff, pct, None, None, None)


RATIO_UP = [s("ISRATIO", "2026Q2", 1.32, 1.30), s("ISRATIO", "2026Q3", 1.35, 1.32)]
# Q2 rose 0.02 but Q3 only 0.005, under the 0.01 threshold.
RATIO_UP_ONCE = [s("ISRATIO", "2026Q2", 1.32, 1.30), s("ISRATIO", "2026Q3", 1.325, 1.32)]


def test_ratio_up_two_quarters_triggers_with_both_changes():
    from supply_qbr.findings import watch_ratio_up

    item = watch_ratio_up(RATIO_UP)
    assert item.rule == "watch_ratio_up_two_quarters"
    # 1.32 - 1.30 = +0.02 and 1.35 - 1.32 = +0.03
    assert [(e.quarter, e.label, e.text) for e in item.evidence] == [
        ("2026Q2", "Inventories/sales QoQ", "+0.02"),
        ("2026Q3", "Inventories/sales QoQ", "+0.03"),
    ]


def test_ratio_up_two_quarters_not_triggered_by_one_quarter():
    from supply_qbr.findings import watch_ratio_up

    assert watch_ratio_up(RATIO_UP_ONCE) is None
    assert watch_ratio_up(RATIO_UP[-1:]) is None


def test_stock_building_needs_ratio_up_and_orders_down_one_percent():
    from supply_qbr.findings import watch_stock_building

    # (588,000 - 600,000) / 600,000 = -2.0%
    falling = s("AMTMNO", "2026Q3", 588000, 600000, pct=-2.0)
    item = watch_stock_building(RATIO_UP, falling)
    assert item.rule == "watch_stock_building_orders_falling"
    assert [e.text for e in item.evidence] == ["+0.02", "+0.03", "-2.0%"]
    assert item.evidence[-1].label == "New orders QoQ"


def test_stock_building_not_triggered_by_small_drop_or_flat_ratio():
    from supply_qbr.findings import watch_stock_building

    # -0.99% is under the 1 percent threshold.
    small = s("AMTMNO", "2026Q3", 594060, 600000, pct=-0.99)
    big = s("AMTMNO", "2026Q3", 588000, 600000, pct=-2.0)
    assert watch_stock_building(RATIO_UP, small) is None
    assert watch_stock_building(RATIO_UP_ONCE, big) is None


def test_freight_down_two_quarters_triggers_at_exactly_one_percent():
    from supply_qbr.findings import watch_freight_down

    # 200 -> 198 is -1.0% (counts: the threshold is "-1.0% or lower");
    # 198 -> 193.05 is -2.5%.
    rows = [s("TSIFRGHT", "2026Q2", 198, 200, pct=-1.0),
            s("TSIFRGHT", "2026Q3", 193.05, 198, pct=-2.5)]
    item = watch_freight_down(rows)
    assert item.rule == "watch_freight_down_two_quarters"
    assert [e.text for e in item.evidence] == ["-1.0%", "-2.5%"]


def test_freight_down_two_quarters_not_triggered_by_real_q3_2026_pattern():
    from supply_qbr.findings import watch_freight_down

    # The committed data: Q2 2026 fell 0.89% (under 1%), Q3 2026 fell 1.05%.
    rows = [s("TSIFRGHT", "2026Q2", 136.77, 138.0, pct=-0.8937),
            s("TSIFRGHT", "2026Q3", 135.33, 136.77, pct=-1.0480)]
    assert watch_freight_down(rows) is None


def test_pressure_high_triggers_above_one_and_not_at_one():
    from supply_qbr.findings import watch_pressure_high

    item = watch_pressure_high(s("GSCPI", "2026Q3", 1.178))
    assert item.rule == "watch_gscpi_high"
    assert [(e.label, e.text) for e in item.evidence] == [("GSCPI average", "1.18")]
    assert watch_pressure_high(s("GSCPI", "2026Q3", 1.0)) is None
    assert watch_pressure_high(s("GSCPI", "2026Q3", -1.5)) is None


def test_trigger_text_comes_from_thresholds():
    from supply_qbr.findings import trigger_text

    assert trigger_text("ratio_up") == "+0.01 or more"
    assert trigger_text("pct_down") == "-1.0% or lower"
    assert trigger_text("above_high") == "above +1.0"


def test_missing_previous_quarter_never_triggers():
    from supply_qbr.findings import passes

    assert not passes("ratio_up", None)
    assert not passes("pct_down", None)
