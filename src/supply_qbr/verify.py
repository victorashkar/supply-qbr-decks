"""Reopen a saved deck and check every figure on it against the data.

Two kinds of "expected" are used, and the difference matters. The content
objects (content.py) are what the deck was drawn from, so comparing with
them only proves the saved file still says what was built. Every figure is
therefore also compared with values worked out here from the warehouse, the
thresholds or provenance, without content.py, so a wrong number content.py
itself produced fails too.

Checks, per slide:
  * layout comes from the single QBR master and there are no picture shapes;
  * the headline, section, body and source text equal the content's text
    (catches an edit after rendering);
  * every number token in that text is one the content declared and also one
    the data gives: a level, change or size of change of one of the slide's
    series for the reported quarter, the quarter before or a year earlier
    (from DuckDB quarter averages, formatted with fmt.py), a threshold, a
    count recomputed from the data or the watch table, or a provenance date
    or row count (independent_text_figures). This is a set check: it proves
    the number is a true one, not which sentence slot it fills; the exact
    sentence is checked against the content only;
  * every table cell equals the content's cell; on the five KPI tables
    (summary, demand, inventory, freight, pressure) every numeric cell must
    also equal the value rebuilt from DuckDB using the row label (series)
    and column header (quarter, QoQ or YoY), with changes worked out from
    the two quarter averages rather than read from dbt's change columns
    (independent_cells);
  * the chart is the expected native type (line with markers or clustered
    column), and every category and point read back from the chart XML
    equals the quarter average from DuckDB divided by the chart's scale,
    read straight from the warehouse (not from the content objects);
  * the reported quarter, and only it, is drawn in the accent colour;
  * threshold series (the GSCPI +1.0 and -1.0 lines) follow the data series,
    and every point equals the value in findings.THRESHOLDS;
  * watch list rows: which series, quarter and field a row reports comes
    from the content's evidence list; the reading itself is read again from
    DuckDB, re-formatted and compared with the Value cell, and re-tested
    against its threshold in findings.THRESHOLDS; the Trigger cell must
    state that threshold. An empty watch list must have no table;
  * method and sources table: each row is rebuilt from sources.SERIES and the
    provenance record (data/extract/provenance.json) and compared cell by
    cell; the rows must cover every deck series once, each raw file's URL in
    provenance must equal the URL in sources.py, and the dates and row count
    in the steps text must be the ones in provenance;
  * speaker notes are non-empty and name every series on the slide;
  * layout (see layout.py): every shape, and the data label on the master,
    lies inside the slide; no two of them overlap, with each table taken at
    the height it grows to once its cells wrap; and the text of every text
    box fits its box at its font size, so a long headline fails instead of
    running over the chart in PowerPoint.

A "figure" is one number token in slide text, one numeric table cell, or one
chart point. The report counts how many were checked and how many matched,
per slide and per deck, and DeckReport.to_dict() gives the same counts (and
every error) as plain data for `supply-qbr verify --json`.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from pptx import Presentation
from pptx.enum.chart import XL_CHART_TYPE
from pptx.enum.shapes import MSO_SHAPE_TYPE

from . import fmt
from .content import DeckContent, SlideContent
from .content import DECK_SERIES
from .findings import THRESHOLDS, WATCH_RULES, passes, reading_text, trigger_text
from .layout import (
    DEFAULT_SIZE_PT,
    Box,
    Paragraph,
    bounds_problem,
    fit_problem,
    overlap_problems,
    table_height,
)
from .provenance import Provenance
from .sources import SERIES
from .template import ACCENT, CONTENT_LAYOUT, MASTER_LABEL_NAME
from .warehouse import IncompleteQuarterError, Warehouse, quarter_label, shift_quarter

# Quarter labels ("Q3 2026") are names, not figures; dates are figures.
QUARTER_LABEL_RE = re.compile(r"\bQ[1-4] \d{4}\b")
NUMBER_RE = re.compile(r"\d{4}-\d{2}-\d{2}|\$?[+-]?\d+(?:\.\d+)?(?:bn|%)?")
# Words in fixed explanatory text that contain digits but are not data.
STATIC_TOKENS = {"2000", "100"}
TOLERANCE = 1e-9
CHART_TYPES = {"line": XL_CHART_TYPE.LINE_MARKERS, "column": XL_CHART_TYPE.COLUMN_CLUSTERED}
# Kinds of figure, each counted separately in the report.
TEXT, CELL, POINT = "text", "cell", "point"
# Version of the JSON layout written by DeckReport.to_dict(); bump it when a
# key is renamed or removed so a reader of an uploaded report can tell.
REPORT_SCHEMA_VERSION = 1
# python-pptx reports a line chart as plain LINE as soon as any one series has
# no markers, which is how the dashed threshold lines are drawn.
THRESHOLD_CHART_TYPES = {"line": XL_CHART_TYPE.LINE}


def number_tokens(text: str) -> list[str]:
    stripped = QUARTER_LABEL_RE.sub(" ", text)
    return [t for t in NUMBER_RE.findall(stripped) if t not in STATIC_TOKENS]


def _bare(token: str) -> str:
    """'+1.2%' and '1.2%' are the same figure written with or without sign."""
    return token.lstrip("+")


def percent(matched: int, checked: int) -> float | None:
    """Share of checked figures that matched, in percent to one decimal.

    None when nothing was checked, so an empty slide does not read as 100%.
    """
    return None if checked == 0 else round(100.0 * matched / checked, 1)


@dataclass
class SlideReport:
    index: int
    key: str
    checked: int = 0
    matched: int = 0
    text_figures: int = 0
    table_cells: int = 0
    chart_points: int = 0
    errors: list[str] = field(default_factory=list)

    def check(self, ok: bool, message: str, kind: str = TEXT) -> None:
        if kind == TEXT:
            self.text_figures += 1
        elif kind == CELL:
            self.table_cells += 1
        elif kind == POINT:
            self.chart_points += 1
        else:
            raise ValueError(f"unknown figure kind {kind!r}")
        self.checked += 1
        if ok:
            self.matched += 1
        else:
            self.errors.append(message)

    @property
    def ok(self) -> bool:
        return not self.errors and self.checked == self.matched

    def to_dict(self) -> dict:
        return {
            "index": self.index,
            "key": self.key,
            "ok": self.ok,
            "figures_checked": self.checked,
            "figures_matched": self.matched,
            "percent_matched": percent(self.matched, self.checked),
            "text_figures": self.text_figures,
            "table_cells": self.table_cells,
            "chart_points": self.chart_points,
            "errors": list(self.errors),
        }


@dataclass
class DeckReport:
    path: str
    slides: list[SlideReport]
    structural_errors: list[str] = field(default_factory=list)
    quarter: str = ""

    @property
    def checked(self) -> int:
        return sum(s.checked for s in self.slides)

    @property
    def matched(self) -> int:
        return sum(s.matched for s in self.slides)

    @property
    def errors(self) -> list[str]:
        return self.structural_errors + [e for s in self.slides for e in s.errors]

    @property
    def ok(self) -> bool:
        return not self.errors and self.checked == self.matched

    def summary_line(self) -> str:
        return f"verify: {self.matched} of {self.checked} figures match"

    def to_dict(self) -> dict:
        """The report as JSON-ready data: deck totals, then one entry per slide.

        Totals are sums over the slides. `errors` holds the deck-level
        problems (slide count, masters, quarter); each slide lists its own,
        and `error_count` counts both.
        """
        return {
            "schema_version": REPORT_SCHEMA_VERSION,
            "deck": self.path,
            "quarter": self.quarter,
            "ok": self.ok,
            "figures_checked": self.checked,
            "figures_matched": self.matched,
            "percent_matched": percent(self.matched, self.checked),
            "text_figures": sum(s.text_figures for s in self.slides),
            "table_cells": sum(s.table_cells for s in self.slides),
            "chart_points": sum(s.chart_points for s in self.slides),
            "error_count": len(self.errors),
            "errors": list(self.structural_errors),
            "slides": [s.to_dict() for s in self.slides],
        }

    def write_json(self, path: Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2) + "\n", encoding="utf-8")
        return path


def _shape(slide, name):
    for shape in slide.shapes:
        if shape.name == name:
            return shape
    return None


def _text_of(slide, name) -> str | None:
    shape = _shape(slide, name)
    return None if shape is None else shape.text_frame.text


# --- What the data says, worked out here rather than taken from content.py ---
#
# The expected text and cells in SlideContent come from content.py, the same
# code that drew the deck, so comparing the slide with them only catches a
# change made after rendering. The functions below rebuild the numbers from
# the warehouse quarter averages, THRESHOLDS and provenance on their own, so a
# wrong number that content.py put on the slide fails too. Rounding is shared:
# both sides format through fmt.py.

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


def _average(wh: Warehouse, series_id: str, quarter: str) -> float | None:
    try:
        return wh.quarter(series_id, quarter).avg_value
    except IncompleteQuarterError:
        return None


def data_figures(wh: Warehouse, series_id: str, quarter: str) -> set[str]:
    """Every way the deck may print a value of this series for this quarter:
    the level of the quarter, of the one before and of the same quarter a
    year earlier; the change on each, signed; and the size of a percent
    change, as written after "rose" or "fell"."""
    now = _average(wh, series_id, quarter)
    if now is None:
        return set()
    out = {level_of(series_id, now)}
    for back in (1, 4):
        before = _average(wh, series_id, shift_quarter(quarter, -back))
        if before is None:
            continue
        out.add(level_of(series_id, before))
        out.add(change_of(series_id, now, before))
        if series_id in PERCENT_CHANGE:
            out.add(fmt.pct_abs(100 * (now - before) / before))
    return out


def independent_text_figures(
    slide, content: SlideContent, wh: Warehouse, quarter: str, prov: Provenance | None
) -> set[str]:
    """The numbers this slide's text may show, from data, rules and provenance."""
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
        shape = _shape(slide, "Table")
        rows = range(1, len(shape.table.rows)) if shape is not None and shape.has_table else []
        hit = {shape.table.cell(r, 0).text for r in rows}
        out |= {str(len(hit)), str(len(WATCH_RULES))}
        out |= {
            fmt.signed(THRESHOLDS["ratio_move"], 2),
            fmt.pct(-THRESHOLDS["level_move_pct"]),
            fmt.signed(THRESHOLDS["gscpi_high"], 1),
        }
    if content.key == "method" and prov is not None:
        out |= {prov.gscpi_vintage, prov.extract_start, str(prov.rows)}
    return {_bare(f) for f in out}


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
        now = _average(wh, sid, quarter)
        if now is None:
            continue
        for c, head in enumerate(header):
            if head == quarter_label(quarter):
                out[(r, c)] = level_of(sid, now)
            elif head == quarter_label(prev_q):
                before = _average(wh, sid, prev_q)
                out[(r, c)] = "n/a" if before is None else level_of(sid, before)
            elif head in ("QoQ", f"vs {quarter_label(prev_q)}"):
                out[(r, c)] = change_of(sid, now, _average(wh, sid, prev_q))
            elif head in ("YoY", f"vs {quarter_label(prev_y)}"):
                out[(r, c)] = change_of(sid, now, _average(wh, sid, prev_y))
    return out


def _check_text(
    rep: SlideReport, slide, content: SlideContent, data: set[str] | None = None
) -> None:
    """Text must equal content's text, and each number in it must be one the
    content declared and, when `data` is given, one the data gives too."""
    expected = {
        "title": content.headline,
        "Section": content.section.upper(),
        "Source": content.source,
    }
    if content.bullets:
        expected["Body"] = "\n".join(content.bullets)
    found_text = []
    for name, want in expected.items():
        got = slide.shapes.title.text_frame.text if name == "title" else _text_of(slide, name)
        if got != want:
            rep.errors.append(f"slide {rep.index} {name}: text differs: {got!r} != {want!r}")
        if got:
            found_text.append(got)
    allowed = {_bare(f) for f in content.figures}
    for token in number_tokens("\n".join(found_text)):
        if _bare(token) not in allowed:
            rep.check(False, f"slide {rep.index}: number {token!r} not backed by data")
        elif data is not None and _bare(token) not in data:
            rep.check(False, f"slide {rep.index}: number {token!r} is not a value the data gives")
        else:
            rep.check(True, "")
    # Every figure the content intended to show must actually be on the slide.
    shown = Counter(_bare(t) for t in number_tokens("\n".join(found_text)))
    for fig in set(content.figures):
        if shown[_bare(fig)] == 0:
            rep.errors.append(f"slide {rep.index}: expected figure {fig!r} missing")


def _check_table(
    rep: SlideReport, slide, content: SlideContent, wh: Warehouse | None = None, quarter: str = ""
) -> None:
    """Every cell must equal content's cell; on the KPI tables each numeric
    cell must also equal the value rebuilt from the warehouse."""
    if content.table is None:
        return
    shape = _shape(slide, "Table")
    if shape is None or not shape.has_table:
        rep.errors.append(f"slide {rep.index}: table missing")
        return
    table = shape.table
    want = [content.table.header] + content.table.rows
    if len(table.rows) != len(want) or len(table.columns) != len(want[0]):
        rep.errors.append(f"slide {rep.index}: table shape differs")
        return
    truth = {}
    if wh is not None and content.key in KPI_SLIDES:
        labels = [table.cell(r, 0).text for r in range(1, len(table.rows))]
        header = [table.cell(0, c).text for c in range(len(table.columns))]
        truth = independent_cells(header, labels, content.key, wh, quarter)
    for r, row in enumerate(want):
        for c, cell_want in enumerate(row):
            got = table.cell(r, c).text
            # A body cell holding a number is a figure; text cells such as a
            # quarter label or "New orders QoQ" are labels and must still match.
            if r > 0 and c > 0 and number_tokens(cell_want):
                where = f"slide {rep.index} cell ({r},{c})"
                if got != cell_want:
                    rep.check(False, f"{where}: {got!r} != {cell_want!r}", CELL)
                elif content.key in KPI_SLIDES and wh is not None and (r, c) not in truth:
                    rep.check(False, f"{where}: no data value to check {got!r} against", CELL)
                elif (r, c) in truth and got != truth[(r, c)]:
                    rep.check(False, f"{where}: {got!r} != data {truth[(r, c)]!r}", CELL)
                else:
                    rep.check(True, "", CELL)
            elif got != cell_want:
                rep.errors.append(f"slide {rep.index} label ({r},{c}): {got!r} != {cell_want!r}")


def accent_points(series) -> list[int]:
    """Indexes of the points the chart XML draws in the accent colour.

    A highlighted point is a <c:dPt> element under the series with its own
    fill (columns) or marker fill (lines); read it from the XML directly.
    """
    out = []
    for dpt in series._element.xpath("./c:dPt"):
        colours = dpt.xpath(".//a:srgbClr/@val")
        if str(ACCENT) in colours:
            out.append(int(dpt.xpath("./c:idx/@val")[0]))
    return sorted(out)


def _check_chart(rep: SlideReport, slide, content: SlideContent, wh: Warehouse, quarter: str) -> None:
    if content.chart is None:
        return
    shape = _shape(slide, "Chart")
    if shape is None or not shape.has_chart:
        rep.errors.append(f"slide {rep.index}: chart missing")
        return
    spec = content.chart
    types = THRESHOLD_CHART_TYPES if spec.thresholds else CHART_TYPES
    if shape.chart.chart_type != types.get(spec.kind):
        rep.errors.append(
            f"slide {rep.index}: chart type {shape.chart.chart_type} is not a {spec.kind} chart"
        )
    plot = shape.chart.plots[0]
    n = len(spec.categories)
    want_cats = [quarter_label(r.quarter) for r in wh.history(content.chart.series[0][0], quarter, n)]
    if list(plot.categories) != want_cats:
        rep.errors.append(f"slide {rep.index}: chart categories differ")
    got_series = list(plot.series)
    want_n = len(spec.series) + len(spec.thresholds)
    if len(got_series) != want_n:
        rep.errors.append(f"slide {rep.index}: chart has {len(got_series)} series, want {want_n}")
        return
    _check_thresholds(rep, got_series[len(spec.series):], spec.thresholds, n)
    for series, (sid, name, _) in zip(got_series, spec.series):
        if series.name != name:
            rep.errors.append(f"slide {rep.index}: series name {series.name!r} != {name!r}")
        truth = [r.avg_value / spec.scale for r in wh.history(sid, quarter, n)]
        if accent_points(series) != [spec.highlight_index]:
            rep.errors.append(
                f"slide {rep.index}: {sid} accent points {accent_points(series)}, "
                f"want [{spec.highlight_index}]"
            )
        values = list(series.values)
        if len(values) != len(truth):
            rep.errors.append(f"slide {rep.index}: {sid} has {len(values)} points, want {len(truth)}")
            continue
        for i, (got, want) in enumerate(zip(values, truth)):
            rep.check(
                got is not None and abs(got - want) <= TOLERANCE,
                f"slide {rep.index} {sid} point {i}: {got} != {want}",
                POINT,
            )


def _check_thresholds(rep: SlideReport, got_series, thresholds, n: int) -> None:
    """Each threshold line must be flat at THRESHOLDS[key] and never highlighted."""
    for series, (key, name) in zip(got_series, thresholds):
        if series.name != name:
            rep.errors.append(f"slide {rep.index}: series name {series.name!r} != {name!r}")
        if accent_points(series):
            rep.errors.append(f"slide {rep.index}: threshold {key} has accent points")
        values = list(series.values)
        if len(values) != n:
            rep.errors.append(f"slide {rep.index}: threshold {key} has {len(values)} points, want {n}")
            continue
        want = THRESHOLDS[key]
        for i, got in enumerate(values):
            rep.check(
                got is not None and abs(got - want) <= TOLERANCE,
                f"slide {rep.index} threshold {key} point {i}: {got} != {want}",
                POINT,
            )


def _check_watch(rep: SlideReport, slide, content: SlideContent, wh: Warehouse) -> None:
    """Trace every watch-list reading back to the warehouse and its threshold.

    The table cells are already counted as figures by _check_table; these are
    extra checks that report errors without counting the cells twice.
    """
    if content.key != "watch":
        return
    shape = _shape(slide, "Table")
    if not content.evidence:
        if shape is not None:
            rep.errors.append(f"slide {rep.index}: empty watch list should have no table")
        return
    if shape is None or not shape.has_table or len(shape.table.rows) != len(content.evidence) + 1:
        rep.errors.append(f"slide {rep.index}: watch table does not have one row per reading")
        return
    table = shape.table
    for i, ev in enumerate(content.evidence, start=1):
        value = getattr(wh.quarter(ev.series_id, ev.quarter), ev.measure)
        where = f"slide {rep.index} watch row {i} ({ev.series_id} {ev.quarter} {ev.measure})"
        if not passes(ev.test, value):
            rep.errors.append(f"{where}: {value} does not meet {trigger_text(ev.test)}")
        if table.cell(i, 2).text != quarter_label(ev.quarter):
            rep.errors.append(f"{where}: quarter cell {table.cell(i, 2).text!r}")
        if value is None or table.cell(i, 3).text != reading_text(ev.measure, value):
            rep.errors.append(f"{where}: value cell {table.cell(i, 3).text!r} != data {value}")
        if table.cell(i, 4).text != trigger_text(ev.test):
            rep.errors.append(f"{where}: trigger cell {table.cell(i, 4).text!r}")


def _check_method(rep: SlideReport, slide, content: SlideContent, prov: Provenance | None) -> None:
    """Rebuild the sources table from sources.py and provenance.json.

    The expected cells are built here from the two files, not taken from the
    content objects, so a wrong row in content.py is caught as well as a hand
    edit to the saved deck. The cells are already counted as figures by
    _check_table; these checks add errors without counting them twice.
    """
    if content.key != "method":
        return
    if prov is None:
        rep.errors.append(f"slide {rep.index}: no provenance to check the sources table against")
        return
    shape = _shape(slide, "Table")
    if shape is None or not shape.has_table:
        rep.errors.append(f"slide {rep.index}: sources table missing")
        return
    table = shape.table
    header = [table.cell(0, c).text for c in range(len(table.columns))]
    if header != ["Series", "Publisher", "Unit", "Licence", "Retrieved", "Vintage"]:
        rep.errors.append(f"slide {rep.index}: sources table header {header}")
        return
    codes = [table.cell(r, 0).text for r in range(1, len(table.rows))]
    if sorted(codes) != sorted(DECK_SERIES):
        rep.errors.append(f"slide {rep.index}: sources table lists {codes}, want {DECK_SERIES}")
    for r, code in enumerate(codes, start=1):
        where = f"slide {rep.index} sources row {r} ({code})"
        if code not in SERIES or code not in prov.raw_files:
            rep.errors.append(f"{where}: not a series in sources.py and provenance.json")
            continue
        s = SERIES[code]
        if prov.raw_files[code].url != s.url:
            rep.errors.append(f"{where}: provenance URL {prov.raw_files[code].url} != sources.py {s.url}")
        vintage = prov.gscpi_vintage if code == "GSCPI" else "Latest at retrieval"
        want = [code, s.publisher, s.unit, s.licence, prov.retrieved, vintage]
        for c, (name, cell) in enumerate(zip(header, want)):
            got = table.cell(r, c).text
            if got != cell:
                rep.errors.append(f"{where} {name}: {got!r} != {cell!r}")
    body = _text_of(slide, "Body") or ""
    expected = {prov.retrieved, prov.gscpi_vintage, prov.extract_start, str(prov.rows)}
    found = set(number_tokens(body))
    for token in sorted(found - expected):
        rep.errors.append(f"slide {rep.index}: steps text shows {token!r}, not in provenance")
    for token in sorted(expected - found):
        rep.errors.append(f"slide {rep.index}: steps text lacks provenance value {token!r}")


def _check_notes(rep: SlideReport, slide, content: SlideContent) -> None:
    if not slide.has_notes_slide:
        rep.errors.append(f"slide {rep.index}: no speaker notes")
        return
    notes = slide.notes_slide.notes_text_frame.text
    if not notes.strip():
        rep.errors.append(f"slide {rep.index}: empty speaker notes")
    for sid in content.series_ids:
        if sid not in notes:
            rep.errors.append(f"slide {rep.index}: notes do not name {sid}")
    if "average" not in notes:
        rep.errors.append(f"slide {rep.index}: notes do not state the calculation")


def _box(shape, height: int | None = None) -> Box:
    name = "title" if shape.is_placeholder and shape.placeholder_format.idx == 0 else shape.name
    return Box(name, shape.left, shape.top, shape.width, shape.height if height is None else height)


def master_title_size(prs) -> float:
    """Font size of the headline in points, from the master's title style."""
    sz = prs.slide_master._element.xpath("./p:txStyles/p:titleStyle/a:lvl1pPr/a:defRPr/@sz")
    if not sz:
        raise ValueError("slide master has no title font size")
    return int(sz[0]) / 100


def _paragraphs(shape, default_size: float) -> list[Paragraph]:
    out = []
    for p in shape.text_frame.paragraphs:
        sizes = [r.font.size.pt for r in p.runs if r.font.size is not None]
        size = max(sizes) if sizes else default_size
        after = p.space_after.pt if p.space_after is not None else 0.0
        out.append(Paragraph(p.text, size, after))
    return out


def _grown_table_height(shape) -> int:
    table = shape.table
    rows, heights = [], []
    for row in table.rows:
        cells = []
        for c, cell in enumerate(row.cells):
            sizes = [r.font.size.pt for p in cell.text_frame.paragraphs for r in p.runs if r.font.size]
            size = max(sizes) if sizes else DEFAULT_SIZE_PT
            cells.append((cell.text, table.columns[c].width, size))
        rows.append(cells)
        heights.append(row.height)
    return table_height(rows, heights)


def check_layout(rep: SlideReport, slide, prs) -> None:
    """Shapes on the slide, apart from each other, and text inside its box."""
    title_size = master_title_size(prs)
    boxes = []
    for shape in slide.shapes:
        height = _grown_table_height(shape) if shape.has_table else None
        box = _box(shape, height)
        boxes.append(box)
        if shape.has_text_frame and shape.text_frame.text:
            default = title_size if box.name == "title" else DEFAULT_SIZE_PT
            problem = fit_problem(box.name, box, _paragraphs(shape, default))
            if problem:
                rep.errors.append(f"slide {rep.index}: {problem}")
    label = _shape(prs.slide_master, MASTER_LABEL_NAME)
    if label is not None:
        boxes.append(_box(label))
    for box in boxes:
        problem = bounds_problem(box, prs.slide_width, prs.slide_height)
        if problem:
            rep.errors.append(f"slide {rep.index}: {problem}")
    for problem in overlap_problems(boxes):
        rep.errors.append(f"slide {rep.index}: {problem}")


def verify_deck(
    path: Path, wh: Warehouse, deck: DeckContent, provenance: Provenance | None = None
) -> DeckReport:
    """Check a saved deck. `provenance` is the record the sources table must
    match; by default the one the deck content was built from."""
    prov = provenance if provenance is not None else deck.provenance
    prs = Presentation(path)
    report = DeckReport(str(path), [], quarter=deck.quarter)
    if len(prs.slide_masters) != 1:
        report.structural_errors.append(f"{len(prs.slide_masters)} slide masters, want 1")
    if prs.core_properties.subject != deck.quarter:
        report.structural_errors.append(
            f"deck is for {prs.core_properties.subject!r}, expected {deck.quarter!r}"
        )
    slides = list(prs.slides)
    if len(slides) != len(deck.slides):
        report.structural_errors.append(f"{len(slides)} slides, want {len(deck.slides)}")
    for i, (slide, content) in enumerate(zip(slides, deck.slides), start=1):
        rep = SlideReport(i, content.key)
        if slide.slide_layout.name != CONTENT_LAYOUT:
            rep.errors.append(f"slide {i}: layout {slide.slide_layout.name!r}")
        pictures = [s for s in slide.shapes if s.shape_type == MSO_SHAPE_TYPE.PICTURE]
        if pictures:
            rep.errors.append(f"slide {i}: {len(pictures)} picture shapes")
        data = independent_text_figures(slide, content, wh, deck.quarter, prov)
        _check_text(rep, slide, content, data)
        _check_table(rep, slide, content, wh, deck.quarter)
        _check_chart(rep, slide, content, wh, deck.quarter)
        _check_watch(rep, slide, content, wh)
        _check_method(rep, slide, content, prov)
        _check_notes(rep, slide, content)
        check_layout(rep, slide, prs)
        report.slides.append(rep)
    return report
