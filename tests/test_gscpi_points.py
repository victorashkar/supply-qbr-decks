"""The GSCPI is shown as a change in points, never as a percent.

The index can be negative or cross zero, so a percent change of it can point
the wrong way. Both cases below are worked out by hand from the committed
monthly extract, then checked on the committed decks and in the chart XML.
"""

from __future__ import annotations

import csv
from pathlib import Path

import pytest
from lxml import etree
from pptx import Presentation

from supply_qbr import fmt
from supply_qbr.content import change_text
from supply_qbr.template import ACCENT

ROOT = Path(__file__).resolve().parents[1]
C = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"


def _gscpi() -> dict[str, float]:
    with (ROOT / "data/extract/monthly.csv").open() as f:
        return {r["month"]: float(r["value"]) for r in csv.DictReader(f) if r["series_id"] == "GSCPI"}


def test_percent_versus_points_by_hand():
    g = _gscpi()
    # Q1 2023: (1.070354732 - 0.236298741 - 1.175079670) / 3 = -0.341023679 / 3 = -0.113674560
    # Q2 2023: (-1.317010517 - 1.563466852 - 1.094159337) / 3 = -3.974636706 / 3 = -1.324878902
    # change -1.211204342 points; as percent -1.211204342 / -0.113674560 = +1065.5%
    q1_23 = (g["2023-01-01"] + g["2023-02-01"] + g["2023-03-01"]) / 3
    q2_23 = (g["2023-04-01"] + g["2023-05-01"] + g["2023-06-01"]) / 3
    assert q1_23 == pytest.approx(-0.113674560)
    assert q2_23 == pytest.approx(-1.324878902)
    assert change_text("GSCPI", None, q2_23 - q1_23) == "-1.21"
    assert fmt.pct(100 * (q2_23 - q1_23) / q1_23) == "+1065.5%"

    # Q3 2025: (0.013905116 - 0.086280655 - 0.027577838) / 3 = -0.099953377 / 3 = -0.033317792
    # Q3 2026: (0.935537454 + 1.254799423 + 1.344682521) / 3 = 3.535019398 / 3 = 1.178339799
    # change +1.211657591 points; as percent 1.211657591 / -0.033317792 = -3636.7%
    q3_25 = (g["2025-07-01"] + g["2025-08-01"] + g["2025-09-01"]) / 3
    q3_26 = (g["2026-07-01"] + g["2026-08-01"] + g["2026-09-01"]) / 3
    assert q3_25 == pytest.approx(-0.033317792)
    assert q3_26 == pytest.approx(1.178339799)
    assert change_text("GSCPI", None, q3_26 - q3_25) == "+1.21"
    assert fmt.pct(100 * (q3_26 - q3_25) / q3_25) == "-3636.7%"


def _pressure(quarter: str):
    return Presentation(ROOT / f"artifacts/supply-qbr-{quarter}.pptx").slides[4]


@pytest.mark.parametrize("quarter, row", [
    ("2023Q2", ["Std. deviations", "-0.11", "-1.32", "-1.21", "-4.22"]),
    ("2026Q3", ["Std. deviations", "1.60", "1.18", "-0.42", "+1.21"]),
])
def test_committed_decks_show_points_for_the_gscpi(quarter, row):
    [table] = [s.table for s in _pressure(quarter).shapes if s.has_table]
    assert [c.text for c in table.rows[1].cells] == row
    assert not any("%" in c.text for c in table.rows[1].cells)


def test_chart_values_and_highlight_are_in_the_chart_xml():
    """What the verifier relies on: the points are cached as <c:val> in the
    chart part, and the highlighted quarter is a <c:dPt> in the accent colour."""
    [chart] = [s.chart for s in _pressure("2026Q3").shapes if s.has_chart]
    xml = etree.fromstring(chart.part.blob)
    first = xml.find(f".//{C}ser")
    val = first.find(f"{C}val")
    # The points point at the embedded workbook and keep a cached copy.
    assert val.find(f"{C}numRef/{C}f").text == "Sheet1!$B$2:$B$13"
    cached = [float(v.text) for v in val.iter(f"{C}v")]
    values = list(chart.plots[0].series[0].values)
    assert cached == values
    assert values[-1] == pytest.approx(1.178339799)
    dpts = first.findall(f"{C}dPt")
    assert [int(d.find(f"{C}idx").get("val")) for d in dpts] == [11]
    assert str(ACCENT) in etree.tostring(dpts[0]).decode()
