"""Decide what goes on each slide, from the warehouse, before any drawing.

This module is pure: it reads quarterly rows and returns SlideContent
objects (headline, table cells, chart series, notes, and the list of figures
each slide is allowed to show). render.py draws them; verify.py checks a
saved deck against them and against the warehouse.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import fmt
from .findings import (
    THRESHOLDS,
    WATCH_RULES,
    Evidence,
    Finding,
    WatchItem,
    all_findings,
    headline,
    pressure_band,
    ratio_trend,
    trigger_text,
    watch_items,
)
from .layout import Box, Paragraph, text_height
from .provenance import Provenance
from .sources import SERIES
from .template import TITLE_SIZE_PT, region
from .warehouse import QuarterRow, Warehouse, quarter_label, shift_quarter

DECK_SERIES = ["AMTMNO", "ISRATIO", "RETAILIRSA", "TSIFRGHT", "GSCPI"]
CHART_QUARTERS = 12

SHORT_NAMES = {
    "AMTMNO": "New orders, manufacturing",
    "ISRATIO": "Inventories/sales, all business",
    "RETAILIRSA": "Inventories/sales, retail",
    "TSIFRGHT": "Freight index (TSI)",
    "GSCPI": "Supply chain pressure (GSCPI)",
}


CHART_KINDS = ("line", "column")
SLIDE_LAYOUTS = ("standard", "reference")


@dataclass
class ChartSpec:
    categories: list[str]
    # (series_id, display name, values) - values are unrounded quarter averages
    # divided by `scale`.
    series: list[tuple[str, str, list[float]]]
    number_format: str
    highlight_index: int
    # "line": line with markers; "column": clustered columns.
    kind: str = "line"
    # Warehouse value / scale = plotted value. New orders are stored in
    # millions of dollars and plotted in billions, so scale = 1000.
    scale: float = 1.0
    # Constant reference lines drawn as extra chart series after `series`:
    # (THRESHOLDS key, display name). Each point equals THRESHOLDS[key], so the
    # line stays a native, editable series and verify can check it.
    thresholds: list[tuple[str, str]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.kind not in CHART_KINDS:
            raise ValueError(f"chart kind must be one of {CHART_KINDS}, got {self.kind!r}")
        if self.scale <= 0:
            raise ValueError("chart scale must be positive")
        for key, _ in self.thresholds:
            if key not in THRESHOLDS:
                raise ValueError(f"unknown threshold {key!r}")

    def threshold_values(self, key: str) -> list[float]:
        return [THRESHOLDS[key]] * len(self.categories)


@dataclass
class TableSpec:
    header: list[str]
    rows: list[list[str]]
    # Optional column widths as fractions of the table width.
    widths: list[float] | None = None
    # Optional font size in points; by default 11 for wide tables, else 12.
    font_size: int | None = None


@dataclass
class SlideContent:
    key: str
    section: str
    headline: str
    source: str
    notes: str
    series_ids: list[str]
    bullets: list[str] = field(default_factory=list)
    chart: ChartSpec | None = None
    table: TableSpec | None = None
    # Every number that may appear in section, headline, bullets or source.
    figures: list[str] = field(default_factory=list)
    # Watch slide only: the reading behind each table row, in row order, so
    # verify can re-read it from the warehouse and re-test its threshold.
    evidence: list[Evidence] = field(default_factory=list)
    # "standard": chart or table on the left, text on the right.
    # "reference": a full-width table with the text in a band below it.
    layout: str = "standard"

    def __post_init__(self) -> None:
        if self.layout not in SLIDE_LAYOUTS:
            raise ValueError(f"slide layout must be one of {SLIDE_LAYOUTS}, got {self.layout!r}")


@dataclass
class DeckContent:
    quarter: str
    retrieved: str
    slides: list[SlideContent]
    provenance: Provenance | None = None


def level_text(series_id: str, value: float) -> str:
    kind = SERIES[series_id].kind
    if series_id == "AMTMNO":
        return fmt.usd_bn(value)
    if series_id == "GSCPI":
        return fmt.sd(value)
    if kind == "ratio":
        return fmt.ratio(value)
    return fmt.index(value)


def change_text(series_id: str, row_pct: float | None, row_diff: float | None) -> str:
    """Percent change for dollar and freight levels; points for ratios and GSCPI."""
    if row_diff is None:
        return "n/a"
    if series_id in ("AMTMNO", "TSIFRGHT"):
        return fmt.pct(row_pct)
    return fmt.signed(row_diff, 2)


def _source_line(series_ids: list[str], retrieved: str) -> str:
    publishers: dict[str, list[str]] = {}
    for sid in series_ids:
        publishers.setdefault(SERIES[sid].publisher, []).append(sid)
    parts = [f"{pub} ({', '.join(ids)})" for pub, ids in publishers.items()]
    return (
        "Source: " + "; ".join(parts) + f", retrieved {retrieved}. "
        "Quarter = average of its three monthly values."
    )


def _calc_note(series_ids: list[str]) -> str:
    lines = []
    for sid in series_ids:
        s = SERIES[sid]
        how = (
            "change in percent"
            if sid in ("AMTMNO", "TSIFRGHT")
            else "change in points (current minus earlier quarter)"
        )
        lines.append(f"{sid}: {s.name}, {s.unit}. {s.publisher}. Shown as quarter average; {how}.")
    return "\n".join(lines)


def summary_slide(
    quarter: str, hist: dict[str, list[QuarterRow]], findings: list[Finding], retrieved: str
) -> SlideContent:
    prev_q, prev_y = shift_quarter(quarter, -1), shift_quarter(quarter, -4)
    head = headline(quarter, findings, ("orders", "ratio", "gscpi"))
    rows = []
    for sid in DECK_SERIES:
        r = hist[sid][-1]
        rows.append(
            [
                SHORT_NAMES[sid],
                level_text(sid, r.avg_value),
                change_text(sid, r.qoq_pct, r.qoq_diff),
                change_text(sid, r.yoy_pct, r.yoy_diff),
            ]
        )
    table = TableSpec(
        ["Indicator", quarter_label(quarter), f"vs {quarter_label(prev_q)}", f"vs {quarter_label(prev_y)}"],
        rows,
    )
    bullets = [f.sentence for f in findings]
    notes = (
        f"Finding: {head.sentence}.\n"
        "The table shows each indicator's quarter average. Changes are percent for new "
        "orders and the freight index, and points for the two inventories-to-sales "
        "ratios and the GSCPI, because a percent change of an index that crosses zero "
        "is meaningless.\n" + _calc_note(DECK_SERIES)
    )
    return SlideContent(
        key="summary",
        section=f"Executive summary | {quarter_label(quarter)}",
        headline=head.sentence,
        source=_source_line(DECK_SERIES, retrieved),
        notes=notes,
        series_ids=list(DECK_SERIES),
        bullets=bullets,
        table=table,
        figures=head.figures + [x for f in findings for x in f.figures] + [retrieved],
    )


def demand_slide(
    quarter: str, hist: dict[str, list[QuarterRow]], orders: Finding, retrieved: str
) -> SlideContent:
    """Manufacturers' new orders: 12 quarters as columns, in $bn a month."""
    sid = "AMTMNO"
    rows = hist[sid]
    chart = ChartSpec(
        categories=[quarter_label(r.quarter) for r in rows],
        series=[(sid, "New orders, $bn a month (quarter average)",
                 [r.avg_value / 1000 for r in rows])],
        number_format='"$"#,##0"bn"',
        highlight_index=len(rows) - 1,
        kind="column",
        scale=1000.0,
    )
    last = rows[-1]
    prev_q, prev_y = shift_quarter(quarter, -1), shift_quarter(quarter, -4)
    table = TableSpec(
        ["New orders", quarter_label(prev_q), quarter_label(quarter), "QoQ", "YoY"],
        [[
            "Total manufacturing",
            fmt.usd_bn(last.prev_q_value) if last.prev_q_value is not None else "n/a",
            fmt.usd_bn(last.avg_value),
            change_text(sid, last.qoq_pct, last.qoq_diff),
            change_text(sid, last.yoy_pct, last.yoy_diff),
        ]],
    )
    bullets = [
        "Each column is the average monthly value of new orders received by US "
        "factories in the quarter, seasonally adjusted.",
    ]
    figures = list(orders.figures)
    if last.prev_y_value is not None:
        year_ago = fmt.usd_bn(last.prev_y_value)
        bullets.append(
            f"A year earlier, in {quarter_label(prev_y)}, orders averaged {year_ago} a month."
        )
        figures.append(year_ago)
    notes = (
        f"Finding: {orders.sentence}\n"
        f"Chart: quarter average of monthly new orders for the last {len(rows)} quarters, "
        f"in billions of dollars (millions / 1,000); the column in the accent colour is "
        f"{quarter_label(quarter)}.\n"
        "Table: QoQ is (this quarter's average - last quarter's) / last quarter's; YoY "
        "compares with the same quarter a year earlier, so leftover seasonality cancels.\n"
        "The 1 percent threshold for 'rose' or 'fell' is in findings.py.\n" + _calc_note([sid])
    )
    return SlideContent(
        key="demand",
        section=f"Demand | {quarter_label(quarter)}",
        headline=orders.sentence,
        source=_source_line([sid], retrieved),
        notes=notes,
        series_ids=[sid],
        bullets=bullets,
        chart=chart,
        table=table,
        figures=figures + [retrieved],
    )


def inventory_slide(
    quarter: str, hist: dict[str, list[QuarterRow]], retrieved: str
) -> SlideContent:
    ids = ["ISRATIO", "RETAILIRSA"]
    trend = ratio_trend(hist["ISRATIO"])
    total = hist["ISRATIO"]
    chart = ChartSpec(
        categories=[quarter_label(r.quarter) for r in total],
        series=[(sid, SHORT_NAMES[sid], [r.avg_value for r in hist[sid]]) for sid in ids],
        number_format="0.00",
        highlight_index=len(total) - 1,
    )
    prev_q = shift_quarter(quarter, -1)
    rows = []
    for sid in ids:
        r = hist[sid][-1]
        rows.append(
            [
                SHORT_NAMES[sid].split(", ")[1].capitalize(),
                fmt.ratio(r.prev_q_value) if r.prev_q_value is not None else "n/a",
                fmt.ratio(r.avg_value),
                change_text(sid, None, r.qoq_diff),
                change_text(sid, None, r.yoy_diff),
            ]
        )
    table = TableSpec(
        ["Ratio", quarter_label(prev_q), quarter_label(quarter), "QoQ", "YoY"], rows
    )
    last = total[-1]
    bullets = [
        "The ratio is months of sales held in stock: lower means leaner inventory.",
    ]
    figures = list(trend.figures)
    if last.prev_y_value is not None:
        year_ago = fmt.ratio(last.prev_y_value)
        bullets.append(f"A year earlier the all-business ratio was {year_ago}.")
        figures.append(year_ago)
    notes = (
        f"Finding: {trend.sentence}\n"
        "Chart: quarter averages of the two monthly ratios for the last "
        f"{len(total)} quarters; the marker in the accent colour is {quarter_label(quarter)}.\n"
        "Table: QoQ is this quarter's average minus last quarter's; YoY is minus the "
        "same quarter a year earlier, both in months of sales.\n" + _calc_note(ids)
    )
    return SlideContent(
        key="inventory",
        section=f"Inventory | {quarter_label(quarter)}",
        headline=trend.sentence,
        source=_source_line(ids, retrieved),
        notes=notes,
        series_ids=ids,
        bullets=bullets,
        chart=chart,
        table=table,
        figures=figures + [retrieved],
    )


def freight_slide(
    quarter: str, hist: dict[str, list[QuarterRow]], freight: Finding, retrieved: str
) -> SlideContent:
    """Freight Transportation Services Index: 12 quarters as a line, index 2000 = 100."""
    sid = "TSIFRGHT"
    rows = hist[sid]
    chart = ChartSpec(
        categories=[quarter_label(r.quarter) for r in rows],
        series=[(sid, "Freight index, 2000 = 100 (quarter average)",
                 [r.avg_value for r in rows])],
        number_format="0.0",
        highlight_index=len(rows) - 1,
    )
    last = rows[-1]
    prev_q, prev_y = shift_quarter(quarter, -1), shift_quarter(quarter, -4)
    table = TableSpec(
        ["Freight index", quarter_label(prev_q), quarter_label(quarter), "QoQ", "YoY"],
        [[
            "For-hire freight (TSI)",
            fmt.index(last.prev_q_value) if last.prev_q_value is not None else "n/a",
            fmt.index(last.avg_value),
            change_text(sid, last.qoq_pct, last.qoq_diff),
            change_text(sid, last.yoy_pct, last.yoy_diff),
        ]],
    )
    bullets = [
        "The index measures the volume of freight moved by for-hire trucking, rail, "
        "pipeline, inland water and air, seasonally adjusted: goods physically "
        "moving, not just ordered.",
    ]
    figures = list(freight.figures)
    if last.prev_y_value is not None:
        year_ago = fmt.index(last.prev_y_value)
        bullets.append(
            f"A year earlier, in {quarter_label(prev_y)}, the index averaged {year_ago}."
        )
        figures.append(year_ago)
    notes = (
        f"Finding: {freight.sentence}\n"
        f"Chart: quarter average of the monthly freight index for the last {len(rows)} "
        f"quarters; the marker in the accent colour is {quarter_label(quarter)}.\n"
        "Table: QoQ is (this quarter's average - last quarter's) / last quarter's; YoY "
        "compares with the same quarter a year earlier.\n"
        "The 1 percent threshold for 'rose' or 'fell' is in findings.py; a smaller "
        "move is 'roughly flat'.\n"
        "Read with the demand slide: orders show what was bought, freight shows "
        "whether goods are moving.\n" + _calc_note([sid])
    )
    return SlideContent(
        key="freight",
        section=f"Freight | {quarter_label(quarter)}",
        headline=freight.sentence,
        source=_source_line([sid], retrieved),
        notes=notes,
        series_ids=[sid],
        bullets=bullets,
        chart=chart,
        table=table,
        figures=figures + [retrieved],
    )


PRESSURE_THRESHOLDS = [
    ("gscpi_high", f"{fmt.signed(THRESHOLDS['gscpi_high'], 1)}: well above normal"),
    ("gscpi_low", f"{fmt.signed(THRESHOLDS['gscpi_low'], 1)}: well below normal"),
]


def pressure_slide(
    quarter: str, hist: dict[str, list[QuarterRow]], pressure: Finding, retrieved: str
) -> SlideContent:
    """GSCPI: 12 quarter averages as a line, with the +1.0 and -1.0 thresholds as series."""
    sid = "GSCPI"
    rows = hist[sid]
    chart = ChartSpec(
        categories=[quarter_label(r.quarter) for r in rows],
        series=[(sid, "GSCPI, standard deviations (quarter average)",
                 [r.avg_value for r in rows])],
        number_format="0.0",
        highlight_index=len(rows) - 1,
        thresholds=list(PRESSURE_THRESHOLDS),
    )
    last = rows[-1]
    prev_q = shift_quarter(quarter, -1)
    table = TableSpec(
        ["GSCPI", quarter_label(prev_q), quarter_label(quarter), "QoQ", "YoY"],
        [[
            "Std. deviations",
            fmt.sd(last.prev_q_value) if last.prev_q_value is not None else "n/a",
            fmt.sd(last.avg_value),
            change_text(sid, None, last.qoq_diff),
            change_text(sid, None, last.yoy_diff),
        ]],
    )
    high = fmt.signed(THRESHOLDS["gscpi_high"], 1)
    low = fmt.signed(THRESHOLDS["gscpi_low"], 1)
    bands = [pressure_band(r.avg_value) for r in rows]
    n_all, n_high, n_low = str(len(rows)), str(bands.count("high")), str(bands.count("low"))
    bullets = [
        "The index is measured in standard deviations from its long-run average: "
        f"zero is normal pressure; the dashed lines mark {high} and {low}.",
        f"Of the last {n_all} quarters, {n_high} averaged above {high} "
        f"and {n_low} below {low}.",
    ]
    notes = (
        f"Finding: {pressure.sentence}\n"
        f"Chart: quarter average of the monthly GSCPI for the last {len(rows)} quarters; "
        f"the marker in the accent colour is {quarter_label(quarter)}. The two dashed "
        f"lines are constant chart series at {high} and {low} (THRESHOLDS in findings.py), "
        "so they stay editable in Edit Data.\n"
        "Standard deviations: the New York Fed scales the index so that its long-run "
        "average is zero and one standard deviation, the typical size of a swing away "
        "from that average, is one. A reading of +1.0 means pressure one typical swing "
        "above normal. If readings followed a normal distribution, about two thirds "
        "would fall between -1.0 and +1.0, so a quarter outside the band is unusual.\n"
        f"Rule: above {high} is 'well above its long-run average', below {low} 'well "
        "below', otherwise 'within one standard deviation'.\n"
        "Table: QoQ and YoY are changes in points (this quarter's average minus the "
        "earlier quarter's), not percent, because the index crosses zero.\n"
        + _calc_note([sid])
    )
    return SlideContent(
        key="pressure",
        section=f"Supply chain pressure | {quarter_label(quarter)}",
        headline=pressure.sentence,
        source=_source_line([sid], retrieved),
        notes=notes,
        series_ids=[sid],
        bullets=bullets,
        chart=chart,
        table=table,
        figures=list(pressure.figures) + [high, low, n_all, n_high, n_low, retrieved],
    )


WATCH_SERIES = ["ISRATIO", "AMTMNO", "TSIFRGHT", "GSCPI"]
WATCH_HEADER = ["Watch item", "Reading", "Quarter", "Value", "Trigger"]
NO_RULE = "No rule triggered"


def title_fits(text: str) -> bool:
    """True when `text` fits the headline region at the title font size (see layout.py)."""
    box = Box("title", *region("title"))
    return text_height([Paragraph(text, TITLE_SIZE_PT)], box.width) <= box.height


def watch_slide(
    quarter: str, items: list[WatchItem], retrieved: str
) -> SlideContent:
    """Risks and watch list: one table row per reading that tripped a rule."""
    q = quarter_label(quarter)
    n_rules, n_hit = str(len(WATCH_RULES)), str(len(items))
    evidence = [e for item in items for e in item.evidence]
    rows = [
        [item.title, e.label, quarter_label(e.quarter), e.text, trigger_text(e.test)]
        for item in items
        for e in item.evidence
    ]
    if items:
        head = f"Watch next after {q}: " + "; ".join(i.title.lower() for i in items)
        if not title_fits(head):
            # All four rule names (143 characters) run to three lines at 26 pt
            # in a two-line box; any three fit. The table names each rule,
            # so the headline gives the count instead.
            head = f"Watch next after {q}: {n_hit} of {n_rules} watch rules triggered"
        table = TableSpec(list(WATCH_HEADER), rows, widths=[0.28, 0.24, 0.14, 0.12, 0.22])
    else:
        head = f"{NO_RULE} in {q}: nothing on the watch list this quarter"
        table = None
    bullets = [f"{n_hit} of {n_rules} written rules triggered. The rules:"]
    bullets += [f"{title}: {rule}." for _, title, rule in WATCH_RULES]
    # The thresholds quoted in the rule bullets, formatted as in trigger_text.
    figures = [
        n_hit,
        n_rules,
        fmt.signed(THRESHOLDS["ratio_move"], 2),
        fmt.pct(-THRESHOLDS["level_move_pct"]),
        fmt.signed(THRESHOLDS["gscpi_high"], 1),
    ]
    rule_lines = "\n".join(f"- {rid}: {title}: {rule}." for rid, title, rule in WATCH_RULES)
    if items:
        found = "\n".join(
            f"- {i.rule}: " + ", ".join(f"{e.series_id} {e.measure} {quarter_label(e.quarter)} = "
                                         f"{e.text}" for e in i.evidence)
            for i in items
        )
    else:
        found = f"- {NO_RULE}."
    notes = (
        f"Finding: {head}.\n"
        "Each watch item comes from a written rule in findings.py (WATCH_RULES) "
        "using the same thresholds as the other slides. A rule either triggers or "
        "not; nothing here is a forecast.\n"
        f"Rules checked for {q}:\n{rule_lines}\n"
        f"Triggered, with the readings in the table:\n{found}\n"
        "Stock building is the ratio rule plus falling orders, so when it triggers "
        "the ratio rule triggers too and both are listed.\n"
        "Readings are quarter averages of monthly values: QoQ is the change on the "
        "previous quarter, in points for the ratio and percent for orders and freight.\n"
        + _calc_note(WATCH_SERIES)
    )
    return SlideContent(
        key="watch",
        section=f"Risks and watch list | {q}",
        headline=head,
        source=_source_line(WATCH_SERIES, retrieved),
        notes=notes,
        series_ids=list(WATCH_SERIES),
        bullets=bullets,
        table=table,
        figures=figures + [retrieved],
        evidence=evidence,
    )


METHOD_HEADER = ["Series", "Publisher", "Unit", "Licence", "Retrieved", "Vintage"]
FRED_VINTAGE = "Latest at retrieval"


def method_row(sid: str, provenance: Provenance) -> list[str]:
    """One sources table row: what sources.py says about the series, and when
    provenance.json says it was downloaded. Only the GSCPI file carries a
    release date (vintage) of its own; FRED serves its latest revision."""
    s = SERIES[sid]
    vintage = provenance.gscpi_vintage if sid == "GSCPI" else FRED_VINTAGE
    return [sid, s.publisher, s.unit, s.licence, provenance.retrieved, vintage]


def method_slide(quarter: str, provenance: Provenance) -> SlideContent:
    """Method and sources: where every figure came from and how it was calculated."""
    p = provenance
    rows = [method_row(sid, p) for sid in DECK_SERIES]
    table = TableSpec(list(METHOD_HEADER), rows,
                      widths=[0.10, 0.19, 0.21, 0.28, 0.105, 0.115], font_size=10)
    steps = [
        f"Fetch: the five monthly CSV files were downloaded on {p.retrieved} and stored "
        "with a checksum each; for the GSCPI the newest release column, "
        f"dated {p.gscpi_vintage}, is read.",
        f"Extract: months from {p.extract_start} onward are kept, {p.rows} rows in all, "
        "and committed so the deck rebuilds offline.",
        "Quarter: the average of its three monthly values, in DuckDB SQL; a quarter "
        "with fewer than three months is refused.",
        "Change: percent for new orders and freight; points (current minus earlier "
        "quarter) for the two inventory ratios and the GSCPI, which crosses zero.",
        "Words and rounding: rules with written thresholds in findings.py choose the "
        "sentences; every number is rounded once, in fmt.py.",
        "Check: the saved deck is reopened and every figure is compared with DuckDB, "
        "the thresholds and, on this slide, provenance.json and sources.py.",
    ]
    q = quarter_label(quarter)
    head = f"Every figure in this deck comes from five public series downloaded on {p.retrieved}"
    files = "\n".join(
        f"- {sid}: {p.raw_files[sid].url} ({p.raw_files[sid].bytes} bytes, "
        f"SHA-256 {p.raw_files[sid].sha256})"
        for sid in DECK_SERIES
    )
    notes = (
        f"Finding: {head}.\n"
        "Every cell in the table is read from two files: the series code, publisher, "
        "unit and licence from src/supply_qbr/sources.py, the retrieval date and GSCPI "
        "vintage from data/extract/provenance.json. The verifier rebuilds each row "
        "from those files and compares it with the slide.\n"
        "Vintage: FRED serves the latest revision of each series, so a FRED series is "
        "as published on the retrieval date. The New York Fed file has one column per "
        f"monthly release; the deck reads the newest, released {p.gscpi_vintage}.\n"
        f"Raw downloads, as recorded on {p.retrieved}:\n{files}\n"
        f"Extract: data/extract/monthly.csv, {p.rows} rows from {p.extract_start}, "
        f"SHA-256 {p.extract_sha256}.\n"
        f"Every quarter in this {q} deck is the average of three monthly values; "
        "nothing in the deck is company data.\n" + _calc_note(DECK_SERIES)
    )
    return SlideContent(
        key="method",
        section=f"Method and sources | {q}",
        headline=head,
        source=(
            "Source: data/extract/provenance.json and src/supply_qbr/sources.py in "
            f"this project; data retrieved {p.retrieved}."
        ),
        notes=notes,
        series_ids=list(DECK_SERIES),
        bullets=steps,
        table=table,
        figures=[p.retrieved, p.gscpi_vintage, p.extract_start, str(p.rows)],
        layout="reference",
    )


def build_content(wh: Warehouse, quarter: str, provenance: Provenance) -> DeckContent:
    provenance.require(DECK_SERIES)
    retrieved = provenance.retrieved
    hist = {sid: wh.history(sid, quarter, CHART_QUARTERS) for sid in DECK_SERIES}
    findings = all_findings(hist)
    orders = next(f for f in findings if f.rule.startswith("orders_"))
    freight = next(f for f in findings if f.rule.startswith("freight_"))
    pressure = next(f for f in findings if f.rule.startswith("gscpi_"))
    slides = [
        summary_slide(quarter, hist, findings, retrieved),
        demand_slide(quarter, hist, orders, retrieved),
        inventory_slide(quarter, hist, retrieved),
        freight_slide(quarter, hist, freight, retrieved),
        pressure_slide(quarter, hist, pressure, retrieved),
        watch_slide(quarter, watch_items(hist), retrieved),
        method_slide(quarter, provenance),
    ]
    return DeckContent(quarter, retrieved, slides, provenance)
