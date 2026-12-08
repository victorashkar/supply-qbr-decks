"""The verifier is split into modules; these tests pin the seams.

* supply_qbr.verify still offers every name other code imports, and they are
  the same objects as in the module that defines them;
* truth.py, which works out what the data says, never imports python-pptx:
  it cannot read the saved deck, so it cannot agree with a wrong deck by
  copying from it;
* the small pure functions give the values worked out by hand below.
"""

from __future__ import annotations

import ast
from pathlib import Path
from types import SimpleNamespace

import pytest
from pptx import Presentation

import supply_qbr.verify as verify
from supply_qbr.findings import WATCH_RULES
from supply_qbr.verify import geometry, reading, report, truth

PACKAGE = Path(verify.__file__).parent


@pytest.mark.parametrize(
    "name, module",
    [
        ("verify_deck", verify),
        ("DeckReport", report),
        ("SlideReport", report),
        ("percent", report),
        ("TEXT", report),
        ("CELL", report),
        ("POINT", report),
        ("number_tokens", reading),
        ("accent_points", reading),
        ("data_figures", truth),
        ("independent_cells", truth),
        ("independent_text_figures", truth),
        ("check_layout", geometry),
        ("master_title_size", geometry),
    ],
)
def test_public_name_is_reexported_unchanged(name, module):
    assert name in verify.__all__
    assert getattr(verify, name) is getattr(module, name)


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            out.add("." * node.level + (node.module or ""))
    return out


def test_truth_does_not_read_the_deck():
    imports = _imports(PACKAGE / "truth.py")
    assert not any(m == "pptx" or m.startswith("pptx.") for m in imports)
    # Of the verify modules it may use only the token rule, not the checks.
    assert {m for m in imports if m.startswith(".") and not m.startswith("..")} == {".reading"}


def test_report_has_no_pptx_or_data_dependency():
    imports = _imports(PACKAGE / "report.py")
    assert not any(m.startswith(("pptx", "..", ".")) for m in imports)


def test_number_tokens_skip_quarter_labels_and_fixed_words():
    text = "Q3 2026: orders rose 1.2% to $668.8bn (index 2000 = 100), ratio +0.02 on 2026-12-06"
    assert reading.number_tokens(text) == ["1.2%", "$668.8bn", "+0.02", "2026-12-06"]


def test_bare_drops_only_a_leading_plus():
    assert reading.bare("+1.2%") == "1.2%"
    assert reading.bare("-1.2%") == "-1.2%"


@pytest.mark.parametrize(
    "series_id, value, want",
    [
        ("AMTMNO", 668_840.0, "$668.8bn"),  # millions of dollars shown in billions
        ("TSIFRGHT", 135.26, "135.3"),
        ("GSCPI", -0.234, "-0.23"),
        ("ISRATIO", 1.3749, "1.37"),
    ],
)
def test_level_of(series_id, value, want):
    assert truth.level_of(series_id, value) == want


@pytest.mark.parametrize(
    "series_id, now, before, want",
    [
        ("AMTMNO", 110.0, 100.0, "+10.0%"),  # 100 * (110 - 100) / 100
        ("TSIFRGHT", 99.0, 100.0, "-1.0%"),
        ("ISRATIO", 1.37, 1.35, "+0.02"),  # ratios change in points
        ("GSCPI", -0.5, 0.25, "-0.75"),
        ("RETAILIRSA", 1.30, 1.30, "0.00"),  # no sign on an unchanged value
        ("AMTMNO", 110.0, None, "n/a"),
    ],
)
def test_change_of(series_id, now, before, want):
    assert truth.change_of(series_id, now, before) == want


def test_watch_text_figures_count_distinct_series_hit():
    # Three rows, two series: the text may say "2" series and the rule count.
    content = SimpleNamespace(key="watch", chart=None)
    got = truth.independent_text_figures(
        content, wh=None, quarter="2026Q3", prov=None, watch_series=["ISRATIO", "ISRATIO", "GSCPI"]
    )
    # Thresholds 0.01 points, 1.0 percent and +1.0 sd, as the watch text writes them.
    assert got == {"2", str(len(WATCH_RULES)), "0.01", "-1.0%", "1.0"}


def test_first_column_reads_body_row_labels():
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    assert reading.first_column(slide, "Table") == []
    shape = slide.shapes.add_table(3, 2, 0, 0, 100, 100)
    shape.name = "Table"
    for r, label in enumerate(["Series", "ISRATIO", "GSCPI"]):
        shape.table.cell(r, 0).text = label
    assert reading.first_column(slide, "Table") == ["ISRATIO", "GSCPI"]

