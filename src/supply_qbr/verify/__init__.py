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

Where each part lives:
  report.py    SlideReport and DeckReport: the counts and the JSON report
  reading.py   shapes, text, number tokens and accent points read from the file
  truth.py     the figures and KPI cells rebuilt from DuckDB, rules, provenance
  checks.py    the per-slide checks: text, table, chart, watch, method, notes
  geometry.py  shapes inside the slide, not overlapping, text fitting its box
This file runs them over a deck in verify_deck().
"""

from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

from ..content import DeckContent
from ..provenance import Provenance
from ..template import CONTENT_LAYOUT
from ..warehouse import Warehouse
from .checks import (
    check_chart,
    check_method,
    check_notes,
    check_table,
    check_text,
    check_watch,
)
from .geometry import check_layout, master_title_size
from .reading import accent_points, first_column, number_tokens
from .report import CELL, POINT, REPORT_SCHEMA_VERSION, TEXT, DeckReport, SlideReport, percent
from .truth import (
    change_of,
    data_figures,
    independent_cells,
    independent_text_figures,
    level_of,
)

__all__ = [
    "CELL",
    "POINT",
    "REPORT_SCHEMA_VERSION",
    "TEXT",
    "DeckReport",
    "SlideReport",
    "accent_points",
    "change_of",
    "check_layout",
    "data_figures",
    "independent_cells",
    "independent_text_figures",
    "level_of",
    "master_title_size",
    "number_tokens",
    "percent",
    "verify_deck",
]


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
        watch_series = first_column(slide, "Table") if content.key == "watch" else []
        data = independent_text_figures(content, wh, deck.quarter, prov, watch_series)
        check_text(rep, slide, content, data)
        check_table(rep, slide, content, wh, deck.quarter)
        check_chart(rep, slide, content, wh, deck.quarter)
        check_watch(rep, slide, content, wh)
        check_method(rep, slide, content, prov)
        check_notes(rep, slide, content)
        check_layout(rep, slide, prs)
        report.slides.append(rep)
    return report
