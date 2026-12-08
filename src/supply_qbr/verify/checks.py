"""The checks run on each saved slide: text, table, chart, watch list,
sources table and speaker notes.

Each takes the SlideReport to fill, the saved slide, and the SlideContent the
slide was drawn from; the ones that compare with data also take the
warehouse and quarter, or the provenance record. Figures (number tokens,
numeric cells, chart points) are counted through rep.check(); anything else
that is wrong is added to rep.errors.
"""

from __future__ import annotations

from collections import Counter

from pptx.enum.chart import XL_CHART_TYPE

from ..content import DECK_SERIES, SlideContent
from ..findings import THRESHOLDS, passes, reading_text, trigger_text
from ..provenance import Provenance
from ..sources import SERIES
from ..warehouse import Warehouse, quarter_label
from .reading import accent_points, bare, find_shape, number_tokens, text_of
from .report import CELL, POINT, SlideReport
from .truth import KPI_SLIDES, independent_cells

TOLERANCE = 1e-9
CHART_TYPES = {"line": XL_CHART_TYPE.LINE_MARKERS, "column": XL_CHART_TYPE.COLUMN_CLUSTERED}
# python-pptx reports a line chart as plain LINE as soon as any one series has
# no markers, which is how the dashed threshold lines are drawn.
THRESHOLD_CHART_TYPES = {"line": XL_CHART_TYPE.LINE}


def check_text(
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
        got = slide.shapes.title.text_frame.text if name == "title" else text_of(slide, name)
        if got != want:
            rep.errors.append(f"slide {rep.index} {name}: text differs: {got!r} != {want!r}")
        if got:
            found_text.append(got)
    allowed = {bare(f) for f in content.figures}
    for token in number_tokens("\n".join(found_text)):
        if bare(token) not in allowed:
            rep.check(False, f"slide {rep.index}: number {token!r} not backed by data")
        elif data is not None and bare(token) not in data:
            rep.check(False, f"slide {rep.index}: number {token!r} is not a value the data gives")
        else:
            rep.check(True, "")
    # Every figure the content intended to show must actually be on the slide.
    shown = Counter(bare(t) for t in number_tokens("\n".join(found_text)))
    for fig in set(content.figures):
        if shown[bare(fig)] == 0:
            rep.errors.append(f"slide {rep.index}: expected figure {fig!r} missing")


def check_table(
    rep: SlideReport, slide, content: SlideContent, wh: Warehouse | None = None, quarter: str = ""
) -> None:
    """Every cell must equal content's cell; on the KPI tables each numeric
    cell must also equal the value rebuilt from the warehouse."""
    if content.table is None:
        return
    shape = find_shape(slide, "Table")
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


def check_chart(rep: SlideReport, slide, content: SlideContent, wh: Warehouse, quarter: str) -> None:
    if content.chart is None:
        return
    shape = find_shape(slide, "Chart")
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


def check_watch(rep: SlideReport, slide, content: SlideContent, wh: Warehouse) -> None:
    """Trace every watch-list reading back to the warehouse and its threshold.

    The table cells are already counted as figures by check_table; these are
    extra checks that report errors without counting the cells twice.
    """
    if content.key != "watch":
        return
    shape = find_shape(slide, "Table")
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


def check_method(rep: SlideReport, slide, content: SlideContent, prov: Provenance | None) -> None:
    """Rebuild the sources table from sources.py and provenance.json.

    The expected cells are built here from the two files, not taken from the
    content objects, so a wrong row in content.py is caught as well as a hand
    edit to the saved deck. The cells are already counted as figures by
    check_table; these checks add errors without counting them twice.
    """
    if content.key != "method":
        return
    if prov is None:
        rep.errors.append(f"slide {rep.index}: no provenance to check the sources table against")
        return
    shape = find_shape(slide, "Table")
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
    body = text_of(slide, "Body") or ""
    expected = {prov.retrieved, prov.gscpi_vintage, prov.extract_start, str(prov.rows)}
    found = set(number_tokens(body))
    for token in sorted(found - expected):
        rep.errors.append(f"slide {rep.index}: steps text shows {token!r}, not in provenance")
    for token in sorted(expected - found):
        rep.errors.append(f"slide {rep.index}: steps text lacks provenance value {token!r}")


def check_notes(rep: SlideReport, slide, content: SlideContent) -> None:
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
