"""What the data says, worked out here rather than taken from content.py.

The expected text and cells in SlideContent come from content.py, the same
code that drew the deck, so comparing the slide with them only catches a
change made after rendering. The functions below rebuild the numbers from
the warehouse quarter averages, THRESHOLDS and provenance on their own, so a
wrong number that content.py put on the slide fails too. Rounding is shared:
both sides format through fmt.py.
"""

from __future__ import annotations

from collections.abc import Iterable

from .. import fmt
from ..content import DECK_SERIES, SlideContent
from ..findings import THRESHOLDS, WATCH_RULES
from ..provenance import Provenance
from ..warehouse import IncompleteQuarterError, Warehouse, quarter_label, shift_quarter
from .reading import bare

# Series whose values may appear in each slide's text.
SLIDE_SERIES = {
    "summary": DECK_SERIES,
    "demand": ["AMTMNO"],
    "inventory": ["ISRATIO", "RETAILIRSA"],
    "freight": ["TSIFRGHT"],
    "pressure": ["GSCPI"],
    "watch": [],
    "method": [],
}
# Changes are shown in percent for these levels, in points for the others.
PERCENT_CHANGE = {"AMTMNO", "TSIFRGHT"}
# Row label in a KPI table -> the series the row reports.
ROW_SERIES = {
    "New orders, manufacturing": "AMTMNO",
    "Inventories/sales, all business": "ISRATIO",
    "Inventories/sales, retail": "RETAILIRSA",
    "Freight index (TSI)": "TSIFRGHT",
    "Supply chain pressure (GSCPI)": "GSCPI",
    "Total manufacturing": "AMTMNO",
    "All business": "ISRATIO",
    "Retail": "RETAILIRSA",
    "For-hire freight (TSI)": "TSIFRGHT",
    "Std. deviations": "GSCPI",
}
KPI_SLIDES = ("summary", "demand", "inventory", "freight", "pressure")


def level_of(series_id: str, value: float) -> str:
    """A quarter average as the deck prints it."""
    if series_id == "AMTMNO":
        return fmt.usd_bn(value)
    if series_id == "TSIFRGHT":
        return fmt.index(value)
    if series_id == "GSCPI":
        return fmt.sd(value)
    return fmt.ratio(value)


def change_of(series_id: str, now: float, before: float | None) -> str:
    """The change from `before` to `now`: percent for levels, points otherwise.

    Worked out from the two quarter averages, as dbt's quarterly.sql does
    (100 * (now - before) / before), not read from its qoq or yoy columns.
    """
    if before is None:
        return "n/a"
    if series_id in PERCENT_CHANGE:
        return fmt.pct(100 * (now - before) / before)
    return fmt.signed(now - before, 2)


def average(wh: Warehouse, series_id: str, quarter: str) -> float | None:
    try:
        return wh.quarter(series_id, quarter).avg_value
    except IncompleteQuarterError:
        return None


def data_figures(wh: Warehouse, series_id: str, quarter: str) -> set[str]:
    """Every way the deck may print a value of this series for this quarter:
    the level of the quarter, of the one before and of the same quarter a
    year earlier; the change on each, signed; and the size of a percent
    change, as written after "rose" or "fell"."""
    now = average(wh, series_id, quarter)
    if now is None:
        return set()
    out = {level_of(series_id, now)}
    for back in (1, 4):
        before = average(wh, series_id, shift_quarter(quarter, -back))
        if before is None:
            continue
        out.add(level_of(series_id, before))
        out.add(change_of(series_id, now, before))
        if series_id in PERCENT_CHANGE:
            out.add(fmt.pct_abs(100 * (now - before) / before))
    return out


def independent_text_figures(
    content: SlideContent,
    wh: Warehouse,
    quarter: str,
    prov: Provenance | None,
    watch_series: Iterable[str] = (),
) -> set[str]:
    """The numbers this slide's text may show, from data, rules and provenance.

    `watch_series` is the series code of each row in the saved watch table;
    the watch slide's text may count how many different series were hit.
    Nothing here opens the deck: the caller reads those codes out of it.
    """
    out: set[str] = set()
    if prov is not None:
        out.add(prov.retrieved)
    for sid in SLIDE_SERIES.get(content.key, []):
        out |= data_figures(wh, sid, quarter)
    if content.key == "pressure" and content.chart is not None:
        high, low = THRESHOLDS["gscpi_high"], THRESHOLDS["gscpi_low"]
        n = len(content.chart.categories)
        values = [r.avg_value for r in wh.history("GSCPI", quarter, n)]
        out |= {fmt.signed(high, 1), fmt.signed(low, 1), str(n)}
        out |= {str(sum(v > high for v in values)), str(sum(v < low for v in values))}
    if content.key == "watch":
        out |= {str(len(set(watch_series))), str(len(WATCH_RULES))}
        out |= {
            fmt.signed(THRESHOLDS["ratio_move"], 2),
            fmt.pct(-THRESHOLDS["level_move_pct"]),
            fmt.signed(THRESHOLDS["gscpi_high"], 1),
        }
    if content.key == "method" and prov is not None:
        out |= {prov.gscpi_vintage, prov.extract_start, str(prov.rows)}
    return {bare(f) for f in out}


def independent_cells(
    header: list[str], labels: list[str], key: str, wh: Warehouse, quarter: str
) -> dict[tuple[int, int], str]:
    """Numeric cells of a KPI table rebuilt from the warehouse.

    The row label says which series a row reports; the column header says
    what each column holds: the quarter's own label is its average, the
    previous quarter's label that quarter's average, "QoQ" or "vs <previous
    quarter>" the change on it, and "YoY" or "vs <same quarter last year>"
    the change on that one. A header this does not know gets no entry, and
    the cell then fails as having nothing to check it against.
    """
    if key not in KPI_SLIDES:
        return {}
    prev_q, prev_y = shift_quarter(quarter, -1), shift_quarter(quarter, -4)
    out = {}
    for r, label in enumerate(labels, start=1):
        sid = ROW_SERIES.get(label)
        if sid is None:
            continue
        now = average(wh, sid, quarter)
        if now is None:
            continue
        for c, head in enumerate(header):
            if head == quarter_label(quarter):
                out[(r, c)] = level_of(sid, now)
            elif head == quarter_label(prev_q):
                before = average(wh, sid, prev_q)
                out[(r, c)] = "n/a" if before is None else level_of(sid, before)
            elif head in ("QoQ", f"vs {quarter_label(prev_q)}"):
                out[(r, c)] = change_of(sid, now, average(wh, sid, prev_q))
            elif head in ("YoY", f"vs {quarter_label(prev_y)}"):
                out[(r, c)] = change_of(sid, now, average(wh, sid, prev_y))
    return out
