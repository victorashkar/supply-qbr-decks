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
    dirs = [_direction(r.qoq_diff, THRESHOLDS["ratio_move"]) for r in rows[-2:]]
    now, before = fmt.ratio(last.avg_value), fmt.ratio(last.prev_q_value)
    q = quarter_label(last.quarter)
    if dirs == ["down", "down"]:
        return Finding(
            "ratio_falling_two_quarters",
            f"The inventories-to-sales ratio fell for a second quarter in a row, "
            f"from {before} to {now} months of sales in {q}.",
            [before, now],
        )
    if dirs == ["up", "up"]:
        return Finding(
            "ratio_rising_two_quarters",
            f"The inventories-to-sales ratio rose for a second quarter in a row, "
            f"from {before} to {now} months of sales in {q}.",
            [before, now],
        )
    word = {"up": "rose", "down": "fell", "flat": "held at about", "unknown": "was"}[dirs[-1]]
    if word == "held at about":
        return Finding(
            "ratio_flat",
            f"The inventories-to-sales ratio held at about {now} months of sales in {q}.",
            [now],
        )
    return Finding(
        f"ratio_{dirs[-1]}",
        f"The inventories-to-sales ratio {word} from {before} to {now} months of sales in {q}.",
        [before, now],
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
    )


def level_change(row: QuarterRow, noun: str, rule: str) -> Finding:
    d = _direction(row.qoq_pct, THRESHOLDS["level_move_pct"])
    q = quarter_label(row.quarter)
    if d == "unknown":
        return Finding(f"{rule}_unknown", f"{noun} has no previous quarter to compare in {q}.")
    if d == "flat":
        p = fmt.pct(row.qoq_pct)
        text = f"{noun} was roughly flat ({p}) on the previous quarter in {q}."
    else:
        p = fmt.pct_abs(row.qoq_pct)
        verb = "rose" if d == "up" else "fell"
        text = f"{noun} {verb} {p} on the previous quarter in {q}."
    return Finding(f"{rule}_{d}", text, [p])


def pressure_level(row: QuarterRow) -> Finding:
    level = fmt.sd(row.avg_value)
    q = quarter_label(row.quarter)
    if row.avg_value > THRESHOLDS["gscpi_high"]:
        state, rule = "well above its long-run average", "gscpi_high"
    elif row.avg_value < THRESHOLDS["gscpi_low"]:
        state, rule = "well below its long-run average", "gscpi_low"
    else:
        state, rule = "within one standard deviation of its long-run average", "gscpi_normal"
    return Finding(
        rule,
        f"Global supply chain pressure averaged {level} standard deviations in {q}, {state}.",
        [level],
    )


def all_findings(hist: dict[str, list[QuarterRow]]) -> list[Finding]:
    """Findings for the last quarter in each history, in slide order."""
    out = [
        level_change(hist["AMTMNO"][-1], "Manufacturers' new orders", "orders"),
        ratio_trend(hist["ISRATIO"]),
        level_change(hist["TSIFRGHT"][-1], "The freight transportation index", "freight"),
        pressure_level(hist["GSCPI"][-1]),
    ]
    warn = inventory_building(hist["ISRATIO"], hist["AMTMNO"][-1])
    if warn:
        out.append(warn)
    return out
