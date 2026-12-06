"""Rules that turn quarterly numbers into plain-English findings.

Each rule has a written threshold (see THRESHOLDS) and returns a Finding with
the sentence and the exact figures it quotes, so the verifier can check every
number in the sentence. Rules only describe what the data shows; they do not
forecast.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import fmt
from .warehouse import QuarterRow, quarter_label

# Written-down thresholds. A move smaller than these is called "flat".
THRESHOLDS = {
    # Inventories-to-sales ratio: change of at least 0.01 months of sales.
    "ratio_move": 0.01,
    # New orders and freight index: quarter-over-quarter change of 1 percent.
    "level_move_pct": 1.0,
    # GSCPI is in standard deviations from its long-run average; above +1.0
    # the New York Fed's index is well above normal pressure.
    "gscpi_high": 1.0,
    "gscpi_low": -1.0,
}


@dataclass(frozen=True)
class Finding:
    rule: str
    sentence: str
    figures: list[str] = field(default_factory=list)
    # A few words for the summary headline, using a subset of `figures`.
    short: str = ""


def _direction(change: float | None, threshold: float) -> str:
    if change is None:
        return "unknown"
    if change >= threshold:
        return "up"
    if change <= -threshold:
        return "down"
    return "flat"


def ratio_trend(rows: list[QuarterRow]) -> Finding:
    """Inventories-to-sales ratio: rising or falling for consecutive quarters."""
    last = rows[-1]
    q = quarter_label(last.quarter)
    now = fmt.ratio(last.avg_value)
    if last.prev_q_value is None:
        return Finding(
            "ratio_unknown",
            f"The inventories-to-sales ratio was {now} months of sales in {q}.",
            [now],
            f"inventory ratio at {now}",
        )
    before = fmt.ratio(last.prev_q_value)
    dirs = [_direction(r.qoq_diff, THRESHOLDS["ratio_move"]) for r in rows[-2:]]
    if dirs == ["down", "down"]:
        return Finding(
            "ratio_falling_two_quarters",
            f"The inventories-to-sales ratio fell for a second quarter in a row, "
            f"from {before} to {now} months of sales in {q}.",
            [before, now],
            f"inventory ratio down again to {now}",
        )
    if dirs == ["up", "up"]:
        return Finding(
            "ratio_rising_two_quarters",
            f"The inventories-to-sales ratio rose for a second quarter in a row, "
            f"from {before} to {now} months of sales in {q}.",
            [before, now],
            f"inventory ratio up again to {now}",
        )
    if dirs[-1] == "flat":
        return Finding(
            "ratio_flat",
            f"The inventories-to-sales ratio held at about {now} months of sales in {q}.",
            [now],
            f"inventory ratio flat at {now}",
        )
    word = "rose" if dirs[-1] == "up" else "fell"
    return Finding(
        f"ratio_{dirs[-1]}",
        f"The inventories-to-sales ratio {word} from {before} to {now} months of sales in {q}.",
        [before, now],
        f"inventory ratio {dirs[-1]} to {now}",
    )


def inventory_building(ratio_rows: list[QuarterRow], orders: QuarterRow) -> Finding | None:
    """Warning rule: ratio up two quarters while new orders fall."""
    dirs = [_direction(r.qoq_diff, THRESHOLDS["ratio_move"]) for r in ratio_rows[-2:]]
    if dirs != ["up", "up"]:
        return None
    if _direction(orders.qoq_pct, THRESHOLDS["level_move_pct"]) != "down":
        return None
    p = fmt.pct_abs(orders.qoq_pct)
    return Finding(
        "inventory_building_orders_falling",
        f"Watch: stock is building relative to sales for a second quarter while "
        f"new orders fell {p} on the quarter.",
        [p],
        "stock building as orders fall",
    )


def level_change(row: QuarterRow, noun: str, rule: str, short_noun: str = "") -> Finding:
    d = _direction(row.qoq_pct, THRESHOLDS["level_move_pct"])
    q = quarter_label(row.quarter)
    short_noun = short_noun or noun.lower()
    if d == "unknown":
        return Finding(
            f"{rule}_unknown",
            f"{noun} has no previous quarter to compare in {q}.",
            [],
            f"{short_noun} not comparable",
        )
    if d == "flat":
        p = fmt.pct(row.qoq_pct)
        text = f"{noun} was roughly flat ({p}) on the previous quarter in {q}."
        short = f"{short_noun} flat"
    else:
        p = fmt.pct_abs(row.qoq_pct)
        verb = "rose" if d == "up" else "fell"
        text = f"{noun} {verb} {p} on the previous quarter in {q}."
        short = f"{short_noun} {d} {p}"
    return Finding(f"{rule}_{d}", text, [p], short)


def pressure_band(value: float) -> str:
    """'high' above +1.0, 'low' below -1.0, otherwise 'normal' (bounds are normal)."""
    if value > THRESHOLDS["gscpi_high"]:
        return "high"
    if value < THRESHOLDS["gscpi_low"]:
        return "low"
    return "normal"


def pressure_level(row: QuarterRow) -> Finding:
    level = fmt.sd(row.avg_value)
    q = quarter_label(row.quarter)
    band = pressure_band(row.avg_value)
    if band == "high":
        state, rule, word = "well above its long-run average", "gscpi_high", "high"
    elif band == "low":
        state, rule, word = "well below its long-run average", "gscpi_low", "low"
    else:
        state, rule, word = (
            "within one standard deviation of its long-run average",
            "gscpi_normal",
            "near normal",
        )
    return Finding(
        rule,
        f"Global supply chain pressure averaged {level} standard deviations in {q}, {state}.",
        [level],
        f"supply chain pressure {word} at {level}",
    )


def all_findings(hist: dict[str, list[QuarterRow]]) -> list[Finding]:
    """Findings for the last quarter in each history, in slide order."""
    out = [
        level_change(hist["AMTMNO"][-1], "Manufacturers' new orders", "orders", "new orders"),
        ratio_trend(hist["ISRATIO"]),
        level_change(hist["TSIFRGHT"][-1], "The freight transportation index", "freight", "freight"),
        pressure_level(hist["GSCPI"][-1]),
    ]
    warn = inventory_building(hist["ISRATIO"], hist["AMTMNO"][-1])
    if warn:
        out.append(warn)
    return out


def headline(quarter: str, findings: list[Finding], rules: tuple[str, ...]) -> Finding:
    """Join the short clauses of the chosen findings into one takeaway line."""
    chosen = [f for f in findings if f.rule.split("_")[0] in rules]
    text = quarter_label(quarter) + ": " + ", ".join(f.short for f in chosen)
    figures = [x for f in chosen for x in f.figures if x in f.short]
    return Finding("headline", text, figures, text)


# --- Watch list -------------------------------------------------------------
#
# Each watch rule looks at the reported quarter (and, for the "two quarters"
# rules, the quarter before it) and either returns a WatchItem with the exact
# readings that tripped it, or None. A reading that is missing (no previous
# quarter) never triggers a rule.

# How a single reading is tested against its threshold.
TESTS = ("ratio_up", "pct_down", "above_high")

MEASURE_LABELS = {
    ("ISRATIO", "qoq_diff"): "Inventories/sales QoQ",
    ("AMTMNO", "qoq_pct"): "New orders QoQ",
    ("TSIFRGHT", "qoq_pct"): "Freight index QoQ",
    ("GSCPI", "avg_value"): "GSCPI average",
}


def passes(test: str, value: float | None) -> bool:
    """True when one reading meets its written threshold."""
    if value is None:
        return False
    if test == "ratio_up":
        return value >= THRESHOLDS["ratio_move"]
    if test == "pct_down":
        return value <= -THRESHOLDS["level_move_pct"]
    if test == "above_high":
        return value > THRESHOLDS["gscpi_high"]
    raise ValueError(f"unknown test {test!r}")


def trigger_text(test: str) -> str:
    """The threshold as printed in the watch table: '+0.01 or more'."""
    if test == "ratio_up":
        return f"{fmt.signed(THRESHOLDS['ratio_move'], 2)} or more"
    if test == "pct_down":
        return f"{fmt.pct(-THRESHOLDS['level_move_pct'])} or lower"
    if test == "above_high":
        return f"above {fmt.signed(THRESHOLDS['gscpi_high'], 1)}"
    raise ValueError(f"unknown test {test!r}")


def reading_text(measure: str, value: float) -> str:
    """Format a reading the same way the rest of the deck does."""
    if measure == "qoq_diff":
        return fmt.signed(value, 2)
    if measure == "qoq_pct":
        return fmt.pct(value)
    if measure == "avg_value":
        return fmt.sd(value)
    raise ValueError(f"unknown measure {measure!r}")


@dataclass(frozen=True)
class Evidence:
    """One reading that met its threshold: which series, quarter and field."""

    series_id: str
    quarter: str
    measure: str  # QuarterRow field: "qoq_diff", "qoq_pct" or "avg_value"
    value: float
    test: str

    @property
    def label(self) -> str:
        return MEASURE_LABELS[(self.series_id, self.measure)]

    @property
    def text(self) -> str:
        return reading_text(self.measure, self.value)


@dataclass(frozen=True)
class WatchItem:
    rule: str
    title: str
    evidence: tuple[Evidence, ...]


def _evidence(rows: list[QuarterRow], measure: str, test: str) -> tuple[Evidence, ...] | None:
    """Evidence for every row, or None if any row misses the threshold."""
    out = []
    for r in rows:
        value = getattr(r, measure)
        if not passes(test, value):
            return None
        out.append(Evidence(r.series_id, r.quarter, measure, value, test))
    return tuple(out)


def watch_ratio_up(ratio: list[QuarterRow]) -> WatchItem | None:
    """Inventories-to-sales ratio up by at least 0.01 in each of the last two quarters."""
    if len(ratio) < 2:
        return None
    ev = _evidence(ratio[-2:], "qoq_diff", "ratio_up")
    if ev is None:
        return None
    return WatchItem("watch_ratio_up_two_quarters", "Inventory ratio up two quarters", ev)


def watch_stock_building(ratio: list[QuarterRow], orders: QuarterRow) -> WatchItem | None:
    """The ratio rule above, plus new orders down at least 1 percent in the quarter."""
    up = watch_ratio_up(ratio)
    falling = _evidence([orders], "qoq_pct", "pct_down")
    if up is None or falling is None:
        return None
    return WatchItem(
        "watch_stock_building_orders_falling", "Stock building as orders fall", up.evidence + falling
    )


def watch_freight_down(freight: list[QuarterRow]) -> WatchItem | None:
    """Freight index down at least 1 percent in each of the last two quarters."""
    if len(freight) < 2:
        return None
    ev = _evidence(freight[-2:], "qoq_pct", "pct_down")
    if ev is None:
        return None
    return WatchItem("watch_freight_down_two_quarters", "Freight down two quarters", ev)


def watch_pressure_high(gscpi: QuarterRow) -> WatchItem | None:
    """GSCPI quarter average above +1.0 (exactly +1.0 does not trigger)."""
    ev = _evidence([gscpi], "avg_value", "above_high")
    if ev is None:
        return None
    return WatchItem("watch_gscpi_high", "Supply chain pressure high", ev)


# (rule id, title, plain description of the rule) in the order they are shown.
WATCH_RULES = [
    (
        "watch_stock_building_orders_falling",
        "Stock building as orders fall",
        f"inventories/sales QoQ {trigger_text('ratio_up')} in each of the last two "
        f"quarters and new orders QoQ {trigger_text('pct_down')}",
    ),
    (
        "watch_ratio_up_two_quarters",
        "Inventory ratio up two quarters",
        f"inventories/sales QoQ {trigger_text('ratio_up')} in each of the last two quarters",
    ),
    (
        "watch_freight_down_two_quarters",
        "Freight down two quarters",
        f"freight index QoQ {trigger_text('pct_down')} in each of the last two quarters",
    ),
    (
        "watch_gscpi_high",
        "Supply chain pressure high",
        f"GSCPI quarter average {trigger_text('above_high')}",
    ),
]


def watch_items(hist: dict[str, list[QuarterRow]]) -> list[WatchItem]:
    """All triggered watch items for the last quarter, in WATCH_RULES order."""
    items = [
        watch_stock_building(hist["ISRATIO"], hist["AMTMNO"][-1]),
        watch_ratio_up(hist["ISRATIO"]),
        watch_freight_down(hist["TSIFRGHT"]),
        watch_pressure_high(hist["GSCPI"][-1]),
    ]
    return [i for i in items if i is not None]
