"""Method and sources slide: every cell traced to sources.py and provenance.json.

The expected rows below are copied by hand from src/supply_qbr/sources.py and
tests/fixtures/provenance.json (retrieved 2026-12-06, GSCPI vintage
2026-12-01, extract from 2018-01-01 with 528 rows).
"""

import dataclasses

import pytest
from pptx import Presentation
from pptx.util import Inches

from supply_qbr.content import build_content
from supply_qbr.provenance import RawFile
from supply_qbr.render import render_deck
from supply_qbr.template import CONTENT_LAYOUT
from supply_qbr.verify import verify_deck
from tests.conftest import PROV

FRED = "US government data, public domain; cite the publisher and FRED"
HAND_ROWS = [
    ["AMTMNO", "US Census Bureau via FRED", "millions of US dollars, seasonally adjusted",
     FRED, "2026-12-06", "Latest at retrieval"],
    ["ISRATIO", "US Census Bureau via FRED", "months of sales", FRED, "2026-12-06",
     "Latest at retrieval"],
    ["RETAILIRSA", "US Census Bureau via FRED", "months of sales", FRED, "2026-12-06",
     "Latest at retrieval"],
    ["TSIFRGHT", "US Bureau of Transportation Statistics via FRED", "index, 2000 = 100",
     FRED, "2026-12-06", "Latest at retrieval"],
    ["GSCPI", "Federal Reserve Bank of New York",
     "standard deviations from the long-run average",
     "Free to use with attribution under the New York Fed terms of use", "2026-12-06",
     "2026-12-01"],
]


@pytest.fixture()
def built(full_wh, tmp_path):
    deck = build_content(full_wh, "2024Q4", PROV)
    return full_wh, deck, render_deck(deck, tmp_path / "deck.pptx")


def _method_shape(prs, name):
    return next(s for s in prs.slides[6].shapes if s.name == name)


def _edit_cell(path, r, c, text):
    prs = Presentation(path)
    _method_shape(prs, "Table").table.cell(r, c).text = text
    prs.save(path)


def test_table_cells_by_hand(full_wh):
    slide = build_content(full_wh, "2024Q4", PROV).slides[-1]
    assert slide.key == "method" and slide.section == "Method and sources | Q4 2024"
    assert slide.table.header == ["Series", "Publisher", "Unit", "Licence", "Retrieved", "Vintage"]
    assert slide.table.rows == HAND_ROWS
    assert slide.headline == (
        "Every figure in this deck comes from five public series downloaded on 2026-12-06"
    )
    assert sorted(slide.figures) == ["2018-01-01", "2026-12-01", "2026-12-06", "528"]


def test_steps_and_notes_state_the_calculation(full_wh):
    slide = build_content(full_wh, "2024Q4", PROV).slides[-1]
    steps = "\n".join(slide.bullets)
    assert "months from 2018-01-01 onward are kept, 528 rows" in steps
    assert "newest release column, dated 2026-12-01" in steps
    assert "average of its three monthly values" in steps
    # The notes carry what does not fit on the slide: URLs and checksums.
    assert "gscpi_interactive_data.csv (237624 bytes, SHA-256 1c83f0da" in slide.notes
    assert "SHA-256 8fedb28d0d3f" in slide.notes


def test_deck_has_seven_slides_on_the_master_and_wide_table(built):
    wh, deck, path = built
    report = verify_deck(path, wh, deck)
    assert report.ok, report.errors
    prs = Presentation(path)
    assert len(prs.slides) == 7
    assert all(s.slide_layout.name == CONTENT_LAYOUT for s in prs.slides)
    table, body = _method_shape(prs, "Table"), _method_shape(prs, "Body")
    assert not any(s.has_chart for s in prs.slides[6].shapes)
    # Full-width table from 0.5 in (column widths are whole EMUs, so the
    # total can be a few EMUs short); the steps band starts at 4.6 in.
    assert table.left == Inches(0.5)
    assert abs(table.width - Inches(12.33)) < 10
    assert body.top == Inches(4.6) and body.top > table.top
    assert [table.table.cell(r, 0).text for r in range(1, 6)] == [r[0] for r in HAND_ROWS]


def test_edited_vintage_cell_is_counted_as_a_mismatch(built):
    wh, deck, path = built
    _edit_cell(path, 5, 5, "2026-11-01")
    report = verify_deck(path, wh, deck)
    method = report.slides[6]
    assert method.matched == method.checked - 1
    assert "slide 7 sources row 5 (GSCPI) Vintage: '2026-11-01' != '2026-12-01'" in method.errors


def test_edited_licence_text_is_caught(built):
    wh, deck, path = built
    _edit_cell(path, 4, 3, "Public domain")
    errors = verify_deck(path, wh, deck).slides[6].errors
    assert any("sources row 4 (TSIFRGHT) Licence: 'Public domain'" in e for e in errors)


def test_series_code_swapped_for_one_not_on_the_deck_is_caught(built):
    wh, deck, path = built
    _edit_cell(path, 2, 0, "PAYEMS")
    errors = verify_deck(path, wh, deck).slides[6].errors
    assert any("sources table lists" in e for e in errors)
    assert any("row 2 (PAYEMS): not a series" in e for e in errors)


def test_deck_checked_against_a_newer_provenance_fails(built):
    """A refetch writes a new provenance.json; the old deck no longer matches it."""
    wh, deck, path = built
    newer = dataclasses.replace(PROV, retrieved="2027-01-08", gscpi_vintage="2027-01-02")
    errors = verify_deck(path, wh, deck, newer).slides[6].errors
    assert any("(GSCPI) Vintage: '2026-12-01' != '2027-01-02'" in e for e in errors)
    assert any("(AMTMNO) Retrieved: '2026-12-06' != '2027-01-08'" in e for e in errors)
    assert any("steps text shows '2026-12-06', not in provenance" in e for e in errors)


def test_provenance_url_that_disagrees_with_sources_is_caught(built):
    wh, deck, path = built
    raw = dict(PROV.raw_files)
    raw["ISRATIO"] = RawFile("ISRATIO.csv", "https://example.org/ISRATIO.csv",
                             raw["ISRATIO"].sha256, raw["ISRATIO"].bytes)
    other = dataclasses.replace(PROV, raw_files=raw)
    errors = verify_deck(path, wh, deck, other).slides[6].errors
    assert errors == [
        "slide 7 sources row 2 (ISRATIO): provenance URL https://example.org/ISRATIO.csv "
        "!= sources.py https://fred.stlouisfed.org/graph/fredgraph.csv?id=ISRATIO"
    ]


def test_reference_layout_refuses_a_chart(full_wh, tmp_path):
    deck = build_content(full_wh, "2024Q4", PROV)
    deck.slides[-1].chart = deck.slides[1].chart
    with pytest.raises(ValueError, match="no chart region"):
        render_deck(deck, tmp_path / "bad.pptx")
