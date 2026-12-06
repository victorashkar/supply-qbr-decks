import io
import zipfile

import pytest
from pptx import Presentation
from pptx.util import Inches

from supply_qbr.content import build_content
from supply_qbr.render import render_deck
from supply_qbr.verify import number_tokens, verify_deck

# A 1x1 transparent PNG, used only to prove the verifier rejects pictures.
PNG_1PX = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082"
)


@pytest.fixture()
def built(full_wh, tmp_path):
    deck = build_content(full_wh, "2024Q4", "2026-12-06")
    path = render_deck(deck, tmp_path / "deck.pptx")
    return full_wh, deck, path


def _tamper(path, edit):
    prs = Presentation(path)
    edit(prs)
    prs.save(path)


def _shape(slide, name):
    return next(s for s in slide.shapes if s.name == name)


def test_clean_deck_passes_with_every_figure_counted(built):
    wh, deck, path = built
    report = verify_deck(path, wh, deck)
    assert report.ok, report.errors
    summary, inventory = report.slides
    # Summary: 3 headline numbers + 5 bullet numbers (orders 1.7%, ratio 1.30
    # and 1.28, freight +0.4%, GSCPI -1.50) + 1 date in the source line = 9
    # text figures, plus 5 rows x 3 numeric columns = 15 cells.
    assert summary.checked == 9 + 15
    # Inventory: headline 2 + year-ago bullet 1 + date 1 = 4 text figures,
    # 2 rows x 4 numeric cells = 8, and 2 series x 12 quarters = 24 points.
    assert inventory.chart_points == 24
    assert inventory.checked == 4 + 8 + 24
    assert report.summary_line() == "verify: 60 of 60 figures match"


def test_chart_is_native_with_embedded_workbook(built):
    _, _, path = built
    names = zipfile.ZipFile(path).namelist()
    assert any(n.startswith("ppt/charts/chart") for n in names)
    assert any(n.startswith("ppt/embeddings/") and n.endswith(".xlsx") for n in names)
    assert not any(n.startswith("ppt/media/") for n in names)


def test_edited_table_cell_is_caught(built):
    wh, deck, path = built

    def edit(prs):
        _shape(prs.slides[0], "Table").table.cell(1, 2).text = "+2.7%"

    _tamper(path, edit)
    report = verify_deck(path, wh, deck)
    assert not report.ok
    assert report.matched == report.checked - 1
    assert any("cell (1,2)" in e for e in report.errors)


def test_edited_chart_value_is_caught(built):
    wh, deck, path = built

    def edit(prs):
        chart = _shape(prs.slides[1], "Chart").chart
        from pptx.chart.data import CategoryChartData

        data = CategoryChartData()
        data.categories = list(chart.plots[0].categories)
        for s in chart.plots[0].series:
            vals = list(s.values)
            vals[-1] += 0.05
            data.add_series(s.name, vals)
        chart.replace_data(data)

    _tamper(path, edit)
    report = verify_deck(path, wh, deck)
    assert any("point 11" in e for e in report.errors)


def test_number_typed_into_text_is_caught(built):
    wh, deck, path = built

    def edit(prs):
        prs.slides[1].shapes.title.text_frame.text = "Ratio fell to 1.25 months of sales"

    _tamper(path, edit)
    errors = verify_deck(path, wh, deck).errors
    assert any("'1.25' not backed by data" in e for e in errors)


def test_picture_and_missing_notes_are_caught(built):
    wh, deck, path = built

    def edit(prs):
        prs.slides[0].shapes.add_picture(io.BytesIO(PNG_1PX), Inches(1), Inches(1))
        prs.slides[1].notes_slide.notes_text_frame.text = ""

    _tamper(path, edit)
    errors = verify_deck(path, wh, deck).errors
    assert any("picture" in e for e in errors)
    assert any("empty speaker notes" in e for e in errors)


def test_deck_labelled_for_another_quarter_is_rejected(built):
    wh, deck, path = built

    def edit(prs):
        prs.core_properties.subject = "2024Q3"

    _tamper(path, edit)
    errors = verify_deck(path, wh, deck).errors
    assert any("deck is for '2024Q3'" in e for e in errors)


def test_number_tokens_skip_quarter_labels_and_keep_dates():
    text = "Q3 2026: orders up 1.2%, $668.8bn; retrieved 2026-12-06; index 2000 = 100"
    assert number_tokens(text) == ["1.2%", "$668.8bn", "2026-12-06"]


def test_line_chart_highlights_only_the_reported_quarter(built):
    _, _, path = built
    from supply_qbr.verify import accent_points

    chart = _shape(Presentation(path).slides[1], "Chart").chart
    assert [accent_points(s) for s in chart.plots[0].series] == [[11], [11]]


def test_chart_spec_rejects_unknown_kind_and_bad_scale():
    from supply_qbr.content import ChartSpec

    with pytest.raises(ValueError, match="chart kind"):
        ChartSpec(["Q1 2024"], [], "0", 0, kind="pie")
    with pytest.raises(ValueError, match="scale"):
        ChartSpec(["Q1 2024"], [], "0", 0, kind="column", scale=0)
