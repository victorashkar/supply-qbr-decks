import io
import zipfile

import pytest
from pptx import Presentation
from pptx.util import Inches

from tests.conftest import PROV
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
    deck = build_content(full_wh, "2024Q4", PROV)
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
    summary, demand, inventory, freight, pressure, watch, method = report.slides
    # Summary: 3 headline numbers + 5 bullet numbers (orders 1.7%, ratio 1.30
    # and 1.28, freight +0.4%, GSCPI -1.50) + 1 date in the source line = 9
    # text figures, plus 5 rows x 3 numeric columns = 15 cells.
    assert summary.checked == 9 + 15
    # Inventory: headline 2 + year-ago bullet 1 + date 1 = 4 text figures,
    # 2 rows x 4 numeric cells = 8, and 2 series x 12 quarters = 24 points.
    assert inventory.chart_points == 24
    assert inventory.checked == 4 + 8 + 24
    # Demand: headline 1.7% + year-ago $570.0bn + date = 3 text figures,
    # 1 row x 4 numeric cells = 4, and 1 series x 12 quarters = 12 points.
    assert demand.chart_points == 12
    assert demand.checked == 3 + 4 + 12
    # Freight: headline +0.4% + year-ago 133.5 + date = 3 text figures,
    # 1 row x 4 numeric cells = 4, and 1 series x 12 quarters = 12 points.
    assert freight.chart_points == 12
    assert freight.checked == 3 + 4 + 12
    # Pressure: headline -1.50 (1) + bullet 1 "+1.0", "-1.0" (2) + bullet 2
    # "12", "1", "+1.0", "1", "-1.0" (5) + date (1) = 9 text figures,
    # 1 row x 4 numeric cells = 4, and 12 GSCPI points + 2 thresholds x 12 = 36.
    assert pressure.chart_points == 36
    assert pressure.checked == 9 + 4 + 36
    # Watch list (no rule triggers on this fixture, so no table): bullet 1
    # "0", "4"; rule bullets "+0.01", "-1.0%", "+0.01", "-1.0%", "+1.0"; date
    # = 8 text figures.
    assert watch.checked == 8 and watch.chart_points == 0
    # Method and sources: headline date, steps "2026-12-06", "2026-12-01",
    # "2018-01-01", "528", source date = 6 text figures, plus 5 Retrieved
    # cells and the GSCPI Vintage cell = 6 cells (all from provenance.json).
    assert method.checked == 6 + 6 and method.chart_points == 0
    # 24 + 19 + 36 + 19 + 49 + 8 + 12 = 167
    assert report.summary_line() == "verify: 167 of 167 figures match"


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
        chart = _shape(prs.slides[2], "Chart").chart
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
        prs.slides[2].shapes.title.text_frame.text = "Ratio fell to 1.25 months of sales"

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

    chart = _shape(Presentation(path).slides[2], "Chart").chart
    assert [accent_points(s) for s in chart.plots[0].series] == [[11], [11]]


def test_chart_spec_rejects_unknown_kind_and_bad_scale():
    from supply_qbr.content import ChartSpec

    with pytest.raises(ValueError, match="chart kind"):
        ChartSpec(["Q1 2024"], [], "0", 0, kind="pie")
    with pytest.raises(ValueError, match="scale"):
        ChartSpec(["Q1 2024"], [], "0", 0, kind="column", scale=0)


def test_demand_chart_is_native_clustered_column_read_back_in_billions(built):
    _, _, path = built
    from pptx.enum.chart import XL_CHART_TYPE

    from supply_qbr.verify import accent_points

    chart = _shape(Presentation(path).slides[1], "Chart").chart
    assert chart.chart_type == XL_CHART_TYPE.COLUMN_CLUSTERED
    [series] = chart.plots[0].series
    # Values come from the chart XML: 500.0 .. 610.0 ($bn), axis from zero.
    assert list(series.values) == pytest.approx([500.0 + 10.0 * i for i in range(12)])
    assert chart.value_axis.minimum_scale == 0
    assert accent_points(series) == [11]


def test_edited_demand_column_is_caught(built):
    wh, deck, path = built

    def edit(prs):
        from pptx.chart.data import CategoryChartData

        chart = _shape(prs.slides[1], "Chart").chart
        [s] = chart.plots[0].series
        vals = list(s.values)
        vals[3] = 531.0  # Q4 2022 is really 530,000m = $530.0bn
        data = CategoryChartData()
        data.categories = list(chart.plots[0].categories)
        data.add_series(s.name, vals)
        chart.replace_data(data)

    _tamper(path, edit)
    report = verify_deck(path, wh, deck)
    assert report.slides[1].errors == ["slide 2 AMTMNO point 3: 531.0 != 530.0"]


def test_demand_chart_swapped_to_line_is_caught(built):
    wh, deck, path = built

    def edit(prs):
        from pptx.chart.data import CategoryChartData
        from pptx.enum.chart import XL_CHART_TYPE

        # Re-draw the same data as a line chart in the same position.
        frame = _shape(prs.slides[1], "Chart")
        old = frame.chart.plots[0]
        data = CategoryChartData()
        data.categories = list(old.categories)
        data.add_series(old.series[0].name, list(old.series[0].values))
        left, top, width, height = frame.left, frame.top, frame.width, frame.height
        frame._element.getparent().remove(frame._element)
        new = prs.slides[1].shapes.add_chart(XL_CHART_TYPE.LINE, left, top, width, height, data)
        new.name = "Chart"

    _tamper(path, edit)
    errors = verify_deck(path, wh, deck).errors
    assert any("is not a column chart" in e for e in errors)


def test_demand_highlight_moved_is_caught(built):
    wh, deck, path = built

    def edit(prs):
        from supply_qbr.template import ACCENT

        [s] = _shape(prs.slides[1], "Chart").chart.plots[0].series
        p = s.points[10]
        p.format.fill.solid()
        p.format.fill.fore_color.rgb = ACCENT

    _tamper(path, edit)
    errors = verify_deck(path, wh, deck).errors
    assert any("accent points [10, 11], want [11]" in e for e in errors)


def test_freight_chart_is_native_line_with_only_the_quarter_highlighted(built):
    _, _, path = built
    from pptx.enum.chart import XL_CHART_TYPE

    from supply_qbr.verify import accent_points

    chart = _shape(Presentation(path).slides[3], "Chart").chart
    assert chart.chart_type == XL_CHART_TYPE.LINE_MARKERS
    [series] = chart.plots[0].series
    assert list(series.values) == pytest.approx([130.0 + 0.5 * i for i in range(12)])
    assert accent_points(series) == [11]


def test_edited_freight_point_and_cell_are_caught(built):
    wh, deck, path = built

    def edit(prs):
        from pptx.chart.data import CategoryChartData

        slide = prs.slides[3]
        chart = _shape(slide, "Chart").chart
        [s] = chart.plots[0].series
        vals = list(s.values)
        vals[7] = 134.0  # Q4 2023 is really 130 + 0.5 * 7 = 133.5
        data = CategoryChartData()
        data.categories = list(chart.plots[0].categories)
        data.add_series(s.name, vals)
        chart.replace_data(data)
        _shape(slide, "Table").table.cell(1, 3).text = "+1.4%"

    _tamper(path, edit)
    report = verify_deck(path, wh, deck)
    assert report.slides[3].errors == [
        "slide 4 cell (1,3): '+1.4%' != '+0.4%'",
        "slide 4 TSIFRGHT point 7: 134.0 != 133.5",
    ]
    assert report.matched == report.checked - 2


def _replace_series(chart, index, values):
    from pptx.chart.data import CategoryChartData

    data = CategoryChartData()
    data.categories = list(chart.plots[0].categories)
    for i, s in enumerate(chart.plots[0].series):
        data.add_series(s.name, values if i == index else list(s.values))
    chart.replace_data(data)


def test_pressure_chart_threshold_series_read_back_from_xml(built):
    _, _, path = built
    from pptx.enum.dml import MSO_LINE_DASH_STYLE

    from supply_qbr.findings import THRESHOLDS
    from supply_qbr.verify import accent_points

    chart = _shape(Presentation(path).slides[4], "Chart").chart
    data, high, low = chart.plots[0].series
    assert list(data.values) == pytest.approx([0.5, 1.5] + [0.5] * 9 + [-1.5])
    assert accent_points(data) == [11]
    assert list(high.values) == [THRESHOLDS["gscpi_high"]] * 12 == [1.0] * 12
    assert list(low.values) == [THRESHOLDS["gscpi_low"]] * 12 == [-1.0] * 12
    for s in (high, low):
        assert accent_points(s) == []
        assert s.format.line.dash_style == MSO_LINE_DASH_STYLE.DASH


def test_moved_threshold_line_is_caught(built):
    wh, deck, path = built

    def edit(prs):
        # Someone drags the +1.0 line down to +0.5 in Edit Data.
        _replace_series(_shape(prs.slides[4], "Chart").chart, 1, [0.5] * 12)

    _tamper(path, edit)
    report = verify_deck(path, wh, deck)
    errors = report.slides[4].errors
    assert len(errors) == 12
    assert errors[0] == "slide 5 threshold gscpi_high point 0: 0.5 != 1.0"
    assert report.matched == report.checked - 12


def test_deleted_threshold_series_is_caught(built):
    wh, deck, path = built

    def edit(prs):
        from pptx.chart.data import CategoryChartData

        chart = _shape(prs.slides[4], "Chart").chart
        data = CategoryChartData()
        data.categories = list(chart.plots[0].categories)
        for s in list(chart.plots[0].series)[:2]:
            data.add_series(s.name, list(s.values))
        chart.replace_data(data)

    _tamper(path, edit)
    errors = verify_deck(path, wh, deck).slides[4].errors
    assert "slide 5: chart has 2 series, want 3" in errors


def test_threshold_series_need_a_line_chart():
    from pptx import Presentation as New

    from supply_qbr.content import ChartSpec
    from supply_qbr.render import _chart

    spec = ChartSpec(["Q1 2024"], [("X", "x", [1.0])], "0", 0, kind="column",
                     thresholds=[("gscpi_high", "high")])
    with pytest.raises(ValueError, match="line charts only"):
        _chart(New().slides.add_slide(New().slide_layouts[6]), spec)
    with pytest.raises(ValueError, match="unknown threshold"):
        ChartSpec(["Q1 2024"], [], "0", 0, thresholds=[("nope", "n")])


def test_long_headline_fails_verification(full_wh, tmp_path):
    """A headline that is right about the data but too long for its box.

    The words are added before rendering, so the text, figures and notes
    all check out; only the layout check can catch it.
    """
    deck = build_content(full_wh, "2024Q4", PROV)
    inventory = deck.slides[2]
    inventory.headline += (
        ", which leaves retailers and wholesalers holding roughly the same weeks of"
        " stock as they did in the previous quarter"
    )
    assert len(inventory.headline) > 134
    path = render_deck(deck, tmp_path / "long.pptx")
    report = verify_deck(path, full_wh, deck)
    assert not report.ok
    assert report.matched == report.checked  # every figure still matches
    # 228 characters at 67 per line need 4 lines: 4 x 31.2 pt + 7.2 pt of
    # margins = 132 pt = 1.83 in, in a box 1.00 in tall that holds 2 lines.
    assert len(inventory.headline) == 228
    assert report.errors == [
        f"slide 3: title text overflows its box: needs 1.83 in of 1.00 in "
        f"({len(inventory.headline)} characters, budget 134 at 26 pt)"
    ]
    assert report.to_dict()["slides"][2]["ok"] is False


def test_shape_moved_off_the_slide_is_caught(built):
    wh, deck, path = built

    def edit(prs):
        _shape(prs.slides[1], "Chart").left = Inches(6)

    _tamper(path, edit)
    errors = verify_deck(path, wh, deck).errors
    assert any(e.startswith("slide 2: Chart is not on the slide") for e in errors)
    # Moved right, the chart now also sits on the table and the text beside it.
    assert "slide 2: Chart overlaps Table" in errors
    assert "slide 2: Chart overlaps Body" in errors


def test_shape_moved_onto_the_data_label_is_caught(built):
    wh, deck, path = built

    def edit(prs):
        _shape(prs.slides[0], "Source").width = Inches(10)  # into the label at 9.6 in

    _tamper(path, edit)
    errors = verify_deck(path, wh, deck).errors
    assert errors == ["slide 1: Source overlaps Data label"]


def test_table_cell_that_wraps_and_grows_into_the_text_below_is_caught(built):
    wh, deck, path = built

    def edit(prs):
        table = _shape(prs.slides[2], "Table").table
        cell = table.cell(1, 0)
        cell.text_frame.paragraphs[0].runs[0].text = " ".join(["Retail"] * 40)

    _tamper(path, edit)
    errors = verify_deck(path, wh, deck).errors
    assert "slide 3: Table overlaps Body" in errors
