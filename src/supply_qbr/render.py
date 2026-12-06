"""Draw DeckContent into a .pptx using native PowerPoint objects only.

Charts are real chart parts with an embedded workbook (right-click, Edit
Data works in PowerPoint), tables are real tables, and no picture shapes are
ever added. Shapes are named ("Section", "Chart", "Table", "Body", "Source")
so verify.py can find them again.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION, XL_MARKER_STYLE
from pptx.enum.dml import MSO_LINE_DASH_STYLE
from pptx.enum.text import PP_ALIGN
from pptx.util import Pt

from .content import ChartSpec, DeckContent, SlideContent, TableSpec
from .repro import normalize_pptx
from .template import (
    ACCENT,
    FONT,
    GREY,
    NAVY,
    SERIES_COLOURS,
    content_layout,
    new_presentation,
    region,
)


def _textbox(slide, name: str, where: str, lines: list[str], size: int, colour, bold=False):
    box = slide.shapes.add_textbox(*region(where))
    box.name = name
    tf = box.text_frame
    tf.word_wrap = True
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        run = p.add_run()
        run.text = line
        run.font.size = Pt(size)
        run.font.name = FONT
        run.font.bold = bold
        run.font.color.rgb = colour
        if len(lines) > 1:
            p.space_after = Pt(6)
    return box


CHART_TYPES = {
    "line": XL_CHART_TYPE.LINE_MARKERS,
    "column": XL_CHART_TYPE.COLUMN_CLUSTERED,
}


def _style_line_series(series, colour, highlight_index: int) -> None:
    series.smooth = False
    series.format.line.color.rgb = colour
    series.format.line.width = Pt(2.25)
    series.marker.style = XL_MARKER_STYLE.CIRCLE
    series.marker.size = 5
    series.marker.format.fill.solid()
    series.marker.format.fill.fore_color.rgb = colour
    series.marker.format.line.color.rgb = colour
    # Highlight the reported quarter with a larger accent marker.
    point = series.points[highlight_index]
    point.marker.style = XL_MARKER_STYLE.CIRCLE
    point.marker.size = 10
    point.marker.format.fill.solid()
    point.marker.format.fill.fore_color.rgb = ACCENT
    point.marker.format.line.color.rgb = ACCENT


def _style_column_series(series, colour, highlight_index: int) -> None:
    series.invert_if_negative = False
    series.format.fill.solid()
    series.format.fill.fore_color.rgb = colour
    # Highlight the reported quarter by filling its column in the accent colour.
    point = series.points[highlight_index]
    point.format.fill.solid()
    point.format.fill.fore_color.rgb = ACCENT


def _style_threshold_series(series) -> None:
    """A thin dashed grey line with no markers: a reference, not data."""
    series.smooth = False
    series.format.line.color.rgb = GREY
    series.format.line.width = Pt(1.5)
    series.format.line.dash_style = MSO_LINE_DASH_STYLE.DASH
    series.marker.style = XL_MARKER_STYLE.NONE


def _chart(slide, spec: ChartSpec, where: str = "chart"):
    if spec.thresholds and spec.kind != "line":
        raise ValueError("threshold series are drawn on line charts only")
    data = CategoryChartData(number_format=spec.number_format)
    data.categories = spec.categories
    for _, name, values in spec.series:
        data.add_series(name, values)
    for key, name in spec.thresholds:
        data.add_series(name, spec.threshold_values(key))
    frame = slide.shapes.add_chart(CHART_TYPES[spec.kind], *region(where), data)
    frame.name = "Chart"
    chart = frame.chart
    chart.has_legend = True
    chart.legend.position = XL_LEGEND_POSITION.BOTTOM
    chart.legend.include_in_layout = False
    chart.legend.font.size = Pt(11)
    chart.font.name = FONT
    chart.font.size = Pt(11)
    chart.value_axis.tick_labels.number_format = spec.number_format
    chart.value_axis.tick_labels.number_format_is_linked = False
    chart.value_axis.has_major_gridlines = True
    chart.value_axis.major_gridlines.format.line.color.rgb = GREY
    chart.value_axis.major_gridlines.format.line.width = Pt(0.25)
    if spec.kind == "column":
        # Column length encodes the value, so the axis must start at zero.
        chart.value_axis.minimum_scale = 0
        chart.plots[0].gap_width = 60
    style = _style_column_series if spec.kind == "column" else _style_line_series
    plotted = list(chart.plots[0].series)
    for i, series in enumerate(plotted[: len(spec.series)]):
        style(series, SERIES_COLOURS[i % len(SERIES_COLOURS)], spec.highlight_index)
    for series in plotted[len(spec.series):]:
        _style_threshold_series(series)
    return frame


def _table(slide, spec: TableSpec, where: str = "table"):
    n_rows, n_cols = len(spec.rows) + 1, len(spec.header)
    left, top, width, _ = region(where)
    height = Pt(26) * n_rows
    frame = slide.shapes.add_table(n_rows, n_cols, left, top, width, height)
    frame.name = "Table"
    table = frame.table
    if spec.widths is not None:
        if len(spec.widths) != n_cols:
            raise ValueError(f"{len(spec.widths)} column widths for {n_cols} columns")
        for c, frac in enumerate(spec.widths):
            table.columns[c].width = int(width * frac)
    else:
        first_w = int(width * 0.4) if n_cols > 3 else int(width * 0.5)
        other_w = int((width - first_w) / (n_cols - 1))
        table.columns[0].width = first_w
        for c in range(1, n_cols):
            table.columns[c].width = other_w
    for r, row in enumerate([spec.header] + spec.rows):
        for c, text in enumerate(row):
            cell = table.cell(r, c)
            cell.text = text
            p = cell.text_frame.paragraphs[0]
            font = p.runs[0].font
            font.size = Pt(spec.font_size or (11 if n_cols > 4 else 12))
            font.name = FONT
            font.bold = r == 0
            if c > 0:
                p.alignment = PP_ALIGN.RIGHT
    return frame


def render_slide(prs, content: SlideContent):
    slide = prs.slides.add_slide(content_layout(prs))
    slide.shapes.title.text = content.headline
    _textbox(slide, "Section", "section", [content.section.upper()], 12, ACCENT, bold=True)
    if content.layout == "reference":
        if content.chart is not None:
            raise ValueError("the reference layout has no chart region")
        if content.table is not None:
            _table(slide, content.table, "wide")
        if content.bullets:
            _textbox(slide, "Body", "steps", content.bullets, 12, NAVY)
    elif content.chart is not None:
        _chart(slide, content.chart)
        if content.table is not None:
            _table(slide, content.table, "table")
        if content.bullets:
            _textbox(slide, "Body", "body", content.bullets, 13, NAVY)
    else:
        if content.table is not None:
            _table(slide, content.table, "chart")
        if content.bullets:
            # With nothing in the main region (an empty watch list), the text
            # takes the main region instead of the narrow side column.
            where = "side" if content.table is not None else "chart"
            _textbox(slide, "Body", where, content.bullets, 14, NAVY)
    _textbox(slide, "Source", "source", [content.source], 9, GREY)
    slide.notes_slide.notes_text_frame.text = content.notes
    return slide


def render_deck(deck: DeckContent, path: Path) -> Path:
    prs = new_presentation()
    for content in deck.slides:
        render_slide(prs, content)
    props = prs.core_properties
    props.title = f"Supply chain quarterly business review, {deck.quarter}"
    props.subject = deck.quarter
    props.keywords = "supply-qbr; public data; not company data"
    props.author = "supply-qbr-decks"
    props.last_modified_by = "supply-qbr-decks"
    props.comments = f"Built from public data retrieved {deck.retrieved}."
    props.revision = 1
    # Fixed timestamps so rebuilding the same quarter gives the same metadata.
    stamp = datetime.fromisoformat(deck.retrieved)
    props.created = stamp
    props.modified = stamp
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(path)
    # Zip entry times and the chart workbooks' own creation times come from
    # the clock; pin them so the same quarter gives the same bytes.
    return normalize_pptx(path, stamp)
