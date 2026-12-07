"""Threshold study: what the cutoffs in findings.py do on the committed data.

The rules in findings.py call a quarter-over-quarter move "flat" when it is
smaller than a fixed cutoff (0.01 for the inventories-to-sales ratio, 1
percent for new orders and the freight index) and flag the GSCPI above +1.0.
This module measures, on every complete quarter in the warehouse:

1. How big quarterly moves usually are (quartiles of the absolute change),
   and where the cutoff sits among them.
2. For a few candidate cutoffs around the chosen one, how many quarters are
   called up, flat and down, and how often a move in one direction is
   followed by a move in the same direction the next quarter (persistence;
   the "two quarters in a row" rules lean on this).
3. How many quarters each watch rule fires on at half, the chosen and twice
   the chosen cutoffs, using the same rule functions the deck uses.
4. How the GSCPI quarter averages fall into the three pressure bands.

It only describes the extract; it does not forecast and does not pick the
cutoffs automatically. `supply-qbr study --out docs/threshold-study.md`
writes the report that is committed.
"""

from __future__ import annotations

import statistics
from contextlib import contextmanager
from dataclasses import dataclass

from . import findings
from .findings import THRESHOLDS, pressure_band, watch_items
from .warehouse import QuarterRow, Warehouse, quarter_index, quarter_label

# Series whose moves are called up/flat/down, the QuarterRow field that is
# tested, the THRESHOLDS key and the candidate cutoffs studied.
DIRECTIONAL = (
    ("ISRATIO", "qoq_diff", "ratio_move", (0.005, 0.01, 0.02, 0.03)),
    ("AMTMNO", "qoq_pct", "level_move_pct", (0.5, 1.0, 2.0, 3.0)),
    ("TSIFRGHT", "qoq_pct", "level_move_pct", (0.5, 1.0, 2.0, 3.0)),
)

NAMES = {
    "ISRATIO": "Inventories/sales ratio (change, months of sales)",
    "AMTMNO": "New orders (QoQ percent)",
    "TSIFRGHT": "Freight index (QoQ percent)",
}

WATCH_SERIES = ("ISRATIO", "AMTMNO", "TSIFRGHT", "GSCPI")

# The 2020 pandemic quarters move far more than any other in the extract.
# Quartiles are also shown without them so one year does not set the scale.
SHOCK_YEAR = 2020


def direction(value: float | None, cutoff: float) -> str:
    """Same rule as findings._direction: at or beyond the cutoff is a move."""
    if value is None:
        return "unknown"
    if value >= cutoff:
        return "up"
    if value <= -cutoff:
        return "down"
    return "flat"


def quartiles(values: list[float]) -> tuple[float, float, float]:
    """25th, 50th and 75th percentiles, linear interpolation between ranks
    (statistics.quantiles 'inclusive', the same as numpy's default)."""
    q = statistics.quantiles(values, n=4, method="inclusive")
    return q[0], q[1], q[2]


@dataclass(frozen=True)
class CutoffRow:
    cutoff: float
    up: int
    flat: int
    down: int
    # Quarters after a move (up or down) whose next quarter is also known.
    moves_followed: int
    # Of those, how many moved again in the same direction (the quarters
    # where the deck can say "for a second quarter in a row").
    same_next: int

    @property
    def chance(self) -> float | None:
        """Share of moves followed by a same-direction move if each quarter's
        direction were drawn independently with the observed up, flat and down
        shares: (up^2 + down^2) / (n * (up + down))."""
        n = self.up + self.flat + self.down
        moves = self.up + self.down
        return (self.up ** 2 + self.down ** 2) / (n * moves) if moves else None


def cutoff_row(changes: list[float | None], cutoff: float) -> CutoffRow:
    """Counts for one cutoff over consecutive quarters' changes (oldest first)."""
    dirs = [direction(c, cutoff) for c in changes]
    known = [d for d in dirs if d != "unknown"]
    followed = same = 0
    for prev, cur in zip(dirs, dirs[1:]):
        if prev in ("up", "down") and cur != "unknown":
            followed += 1
            if cur == prev:
                same += 1
    return CutoffRow(
        cutoff,
        known.count("up"),
        known.count("flat"),
        known.count("down"),
        followed,
        same,
    )


@dataclass(frozen=True)
class SeriesStudy:
    series_id: str
    field: str
    chosen: float
    first: str
    last: str
    n: int
    q_all: tuple[float, float, float]
    q_no_shock: tuple[float, float, float]
    n_no_shock: int
    rows: tuple[CutoffRow, ...]

    @property
    def flat_share(self) -> float:
        row = next(r for r in self.rows if r.cutoff == self.chosen)
        return row.flat / self.n


def _consecutive(rows: list[QuarterRow]) -> None:
    """The persistence counts assume rows[i + 1] is the quarter after rows[i]."""
    idx = [quarter_index(r.quarter) for r in rows]
    if idx != list(range(idx[0], idx[0] + len(idx))):
        raise ValueError(f"{rows[0].series_id} has a gap in its quarters")


def study_series(rows: list[QuarterRow], field: str, key: str, cutoffs: tuple[float, ...]) -> SeriesStudy:
    _consecutive(rows)
    changes = [getattr(r, field) for r in rows]
    known = [(r.quarter, abs(c)) for r, c in zip(rows, changes) if c is not None]
    absolute = [a for _, a in known]
    no_shock = [a for q, a in known if not q.startswith(str(SHOCK_YEAR))]
    return SeriesStudy(
        rows[0].series_id,
        field,
        THRESHOLDS[key],
        next(q for q, _ in known),
        known[-1][0],
        len(absolute),
        quartiles(absolute),
        quartiles(no_shock),
        len(no_shock),
        tuple(cutoff_row(changes, c) for c in cutoffs),
    )


@contextmanager
def scaled_thresholds(factor: float):
    """Temporarily multiply the three move cutoffs and the GSCPI band by factor."""
    saved = dict(THRESHOLDS)
    try:
        for k in THRESHOLDS:
            THRESHOLDS[k] = saved[k] * factor
        yield
    finally:
        THRESHOLDS.clear()
        THRESHOLDS.update(saved)


def watch_counts(hist: dict[str, list[QuarterRow]], factors=(0.5, 1.0, 2.0)) -> dict:
    """For each factor, {rule id: [quarters it fires on]} over every quarter
    in which all four series have the two quarters the rules look at."""
    by_q = {s: {r.quarter: i for i, r in enumerate(hist[s])} for s in WATCH_SERIES}
    common = [q for q in by_q["ISRATIO"] if all(q in by_q[s] for s in WATCH_SERIES)]
    usable = [q for q in common if all(by_q[s][q] >= 1 for s in WATCH_SERIES)]
    out: dict[float, dict[str, list[str]]] = {}
    for f in factors:
        fired: dict[str, list[str]] = {rule: [] for rule, _, _ in findings.WATCH_RULES}
        with scaled_thresholds(f):
            for q in usable:
                window = {s: hist[s][: by_q[s][q] + 1] for s in WATCH_SERIES}
                for item in watch_items(window):
                    fired[item.rule].append(q)
        out[f] = fired
    return {"quarters": usable, "fired": out}


@dataclass(frozen=True)
class PressureStudy:
    n: int
    first: str
    last: str
    high: tuple[str, ...]
    low: tuple[str, ...]
    mean: float
    sd: float


def study_pressure(rows: list[QuarterRow]) -> PressureStudy:
    values = [r.avg_value for r in rows]
    return PressureStudy(
        len(rows),
        rows[0].quarter,
        rows[-1].quarter,
        tuple(r.quarter for r in rows if pressure_band(r.avg_value) == "high"),
        tuple(r.quarter for r in rows if pressure_band(r.avg_value) == "low"),
        statistics.fmean(values),
        statistics.stdev(values),
    )


def on_hundredths_grid(rows: list[QuarterRow]) -> bool:
    """True when every quarter average is a sum of three two-decimal months,
    that is a whole number of 1/300ths. The ratios are published to two
    decimals, so a quarter average can only move in steps of 0.01 / 3."""
    return all(abs(r.avg_value * 300 - round(r.avg_value * 300)) < 1e-6 for r in rows)


@dataclass(frozen=True)
class Study:
    series: tuple[SeriesStudy, ...]
    watch: dict
    pressure: PressureStudy
    ratio_on_grid: bool


def run_study(wh: Warehouse) -> Study:
    hist = {s: wh.quarters(s) for s in WATCH_SERIES}
    series = tuple(study_series(hist[s], f, k, c) for s, f, k, c in DIRECTIONAL)
    return Study(series, watch_counts(hist), study_pressure(hist["GSCPI"]),
                 on_hundredths_grid(hist["ISRATIO"]))


# --- Report -----------------------------------------------------------------


def _num(series_id: str, x: float) -> str:
    return f"{x:.3f}" if series_id == "ISRATIO" else f"{x:.2f}%"


def _share(n: int, d: int) -> str:
    return f"{n} of {d} ({100 * n / d:.0f}%)" if d else "0 of 0"


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{100 * x:.0f}%"


def _quarters(qs) -> str:
    return ", ".join(quarter_label(q) for q in qs) if qs else "none"


def report_markdown(study: Study, command: str) -> str:
    lines = [
        "# Threshold study",
        "",
        f"Generated by `{command}` from the committed extract. Do not edit by",
        "hand; `tests/test_study.py` regenerates it and compares.",
        "",
        "The rules in `src/supply_qbr/findings.py` call a quarter-over-quarter",
        "move flat when it is smaller than a fixed cutoff. This report shows",
        "what those cutoffs do on every complete quarter in the extract. It",
        "describes the data; it does not forecast.",
        "",
        "## 1. How big are quarterly moves?",
        "",
        "Absolute quarter-over-quarter change. The cutoff column is the one the",
        "deck uses; flat share is the part of quarters below it. Quartiles",
        f"are also shown without the {SHOCK_YEAR} quarters, which move far more",
        "than any others.",
        "",
        "| Series | Quarters | 25th pct | Median | 75th pct | Median without "
        f"{SHOCK_YEAR} | Cutoff | Called flat |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for s in study.series:
        flat = next(r for r in s.rows if r.cutoff == s.chosen).flat
        lines.append(
            f"| {NAMES[s.series_id]} | {s.n} ({quarter_label(s.first)} to "
            f"{quarter_label(s.last)}) | {_num(s.series_id, s.q_all[0])} | "
            f"{_num(s.series_id, s.q_all[1])} | {_num(s.series_id, s.q_all[2])} | "
            f"{_num(s.series_id, s.q_no_shock[1])} | {_num(s.series_id, s.chosen)} | "
            f"{_share(flat, s.n)} |"
        )
    lines.append("")
    if study.ratio_on_grid:
        lines += [
            "Every inventories/sales quarter average in the extract is a whole",
            "number of 1/300ths: the ratio is published to two decimals, so a",
            "quarter average moves in steps of about 0.0033. A cutoff of 0.01 is",
            "three such steps: for example each of the three months 0.01 above the",
            "same month of the quarter before.",
            "",
        ]
    lines += [
        "## 2. Candidate cutoffs",
        "",
        "Up, flat and down: quarters called each way. Same direction next",
        "quarter: of the quarters called up or down whose next quarter is in",
        "the data, how many moved the same way again; these are the quarters",
        "where the deck can say \"for a second quarter in a row\". By chance:",
        "the share expected if each quarter's direction were independent of",
        "the last, given the up, flat and down counts.",
        "",
    ]
    for s in study.series:
        lines += [
            f"### {NAMES[s.series_id]}",
            "",
            "| Cutoff | Up | Flat | Down | Same direction next quarter | By chance |",
            "|---|---|---|---|---|---|",
        ]
        for r in s.rows:
            mark = " (used)" if r.cutoff == s.chosen else ""
            lines.append(
                f"| {_num(s.series_id, r.cutoff)}{mark} | {r.up} | {r.flat} | {r.down} | "
                f"{_share(r.same_next, r.moves_followed)} | {_pct(r.chance)} |"
            )
        lines.append("")
    w = study.watch
    n = len(w["quarters"])
    lines += [
        "## 3. Watch rules at half, the chosen and twice the cutoffs",
        "",
        f"Quarters on which each watch rule fires, out of {n} quarters",
        f"({quarter_label(w['quarters'][0])} to {quarter_label(w['quarters'][-1])})",
        "where all four series have the quarter and the one before it. All",
        "cutoffs, including the GSCPI band, are scaled together; the rules are",
        "the functions the deck uses.",
        "",
        "| Rule | x0.5 | x1 (used) | x2 |",
        "|---|---|---|---|",
    ]
    for rule, title, _ in findings.WATCH_RULES:
        cells = [str(len(w["fired"][f][rule])) for f in (0.5, 1.0, 2.0)]
        lines.append(f"| {title} | {' | '.join(cells)} |")
    lines += ["", "Quarters each rule fires on at the cutoffs used:", ""]
    for rule, title, _ in findings.WATCH_RULES:
        lines.append(f"- {title}: {_quarters(w['fired'][1.0][rule])}")
    p = study.pressure
    lines += [
        "",
        "## 4. GSCPI pressure bands",
        "",
        "The GSCPI is published in standard deviations from its average since",
        "September 1997, so +1.0 and -1.0 are one standard deviation of that",
        "whole history by construction.",
        f"Over the {p.n} quarters in the extract ({quarter_label(p.first)} to",
        f"{quarter_label(p.last)}) the quarter average has mean {p.mean:.2f} and",
        f"standard deviation {p.sd:.2f}.",
        "",
        f"- Above +1.0 (high): {len(p.high)} of {p.n}: {_quarters(p.high)}",
        f"- Below -1.0 (low): {len(p.low)} of {p.n}: {_quarters(p.low)}",
        f"- Normal: {p.n - len(p.high) - len(p.low)} of {p.n}",
        "",
    ]
    return "\n".join(lines)
