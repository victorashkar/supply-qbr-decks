"""Reopen a saved deck and check every figure on it against the data.

Checks, per slide:
  * layout comes from the single QBR master and there are no picture shapes;
  * the headline, section, body and source text equal the expected text, and
    every number token found in that text is one the slide is allowed to show;
  * every table cell equals the expected cell;
  * the chart is the expected native type (line with markers or clustered
    column), and every category and point read back from the chart XML
    equals the quarter average from DuckDB divided by the chart's scale,
    read straight from the warehouse (not from the content objects);
  * the reported quarter, and only it, is drawn in the accent colour;
  * threshold series (the GSCPI +1.0 and -1.0 lines) follow the data series,
    and every point equals the value in findings.THRESHOLDS;
  * watch list rows: each reading is read again from DuckDB by series,
    quarter and field, re-formatted and compared with the Value cell, and
    re-tested against its threshold in findings.THRESHOLDS; the Trigger cell
    must state that threshold. An empty watch list must have no table;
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

from .content import DeckContent, SlideContent
from .content import DECK_SERIES
from .findings import THRESHOLDS, passes, reading_text, trigger_text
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
from .warehouse import Warehouse, quarter_label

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


def _check_text(rep: SlideReport, slide, content: SlideContent) -> None:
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
        rep.check(_bare(token) in allowed, f"slide {rep.index}: number {token!r} not backed by data")
    # Every figure the content intended to show must actually be on the slide.
    shown = Counter(_bare(t) for t in number_tokens("\n".join(found_text)))
    for fig in set(content.figures):
        if shown[_bare(fig)] == 0:
            rep.errors.append(f"slide {rep.index}: expected figure {fig!r} missing")


def _check_table(rep: SlideReport, slide, content: SlideContent) -> None:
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
    for r, row in enumerate(want):
        for c, cell_want in enumerate(row):
            got = table.cell(r, c).text
            # A body cell holding a number is a figure; text cells such as a
            # quarter label or "New orders QoQ" are labels and must still match.
            if r > 0 and c > 0 and number_tokens(cell_want):
                rep.check(got == cell_want, f"slide {rep.index} cell ({r},{c}): {got!r} != {cell_want!r}", CELL)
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
        _check_text(rep, slide, content)
        _check_table(rep, slide, content)
        _check_chart(rep, slide, content, wh, deck.quarter)
        _check_watch(rep, slide, content, wh)
        _check_method(rep, slide, content, prov)
        _check_notes(rep, slide, content)
        check_layout(rep, slide, prs)
        report.slides.append(rep)
    return report
