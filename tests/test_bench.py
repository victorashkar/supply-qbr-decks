"""benchmarks/bench.py helpers and the committed benchmarks/results.json.

Hand counts for the chart points: four charts of 12 quarters. Demand,
freight and pressure plot one series each (3 x 12 = 36 data points), the
inventory chart two (24), so 60 data points; the pressure chart adds the
+1.0 and -1.0 threshold lines, 2 x 12 = 24 threshold points. 84 in all.
"""

import importlib.util
import json
import re
from pathlib import Path

import pytest

from supply_qbr.content import build_content
from supply_qbr.render import render_deck
from supply_qbr.repro import sha256_file
from supply_qbr.verify import verify_deck
from tests.conftest import PROV
from tests.test_verify_report import BY_SLIDE

ROOT = Path(__file__).resolve().parents[1]
RESULTS = json.loads((ROOT / "benchmarks" / "results.json").read_text())

_spec = importlib.util.spec_from_file_location("bench", ROOT / "benchmarks" / "bench.py")
bench = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bench)


@pytest.fixture()
def fixture_deck(full_wh):
    return build_content(full_wh, "2024Q4", PROV)


def test_chart_point_split_matches_hand_count(fixture_deck):
    assert bench.chart_point_split(fixture_deck) == {"data": 60, "threshold": 24}


def test_per_slide_rows_match_the_verify_report(full_wh, fixture_deck, tmp_path):
    path = render_deck(fixture_deck, tmp_path / "deck.pptx")
    rows = bench.per_slide(verify_deck(path, full_wh, fixture_deck))
    assert [r["index"] for r in rows] == [1, 2, 3, 4, 5, 6, 7]
    for r in rows:
        text, cells, points = BY_SLIDE[r["key"]]
        assert (r["text_figures"], r["table_cells"], r["chart_points"]) == (text, cells, points)
        assert r["figures_checked"] == r["figures_matched"] == text + cells + points
    assert sum(r["figures_checked"] for r in rows) == 167


def test_built_deck_reads_the_cli_output(tmp_path):
    out = "built out/supply-qbr-2026Q3.pptx (7 slides)\nverify: 167 of 167 figures match\n"
    assert bench.built_deck(out, tmp_path) == (
        tmp_path / "out" / "supply-qbr-2026Q3.pptx",
        "verify: 167 of 167 figures match",
    )


@pytest.mark.parametrize("out", [
    "built out/a.pptx (7 slides)\nverify: 166 of 167 figures match\n",  # one figure wrong
    "verify: 167 of 167 figures match\n",  # no deck written
    "",
])
def test_built_deck_refuses_a_failed_or_odd_build(out, tmp_path):
    with pytest.raises(ValueError):
        bench.built_deck(out, tmp_path)


def test_results_json_describes_the_committed_latest_deck():
    r = RESULTS
    assert r["quarter"] == "2026Q3"
    assert r["deck_sha256"] == sha256_file(ROOT / "artifacts" / "supply-qbr-2026Q3.pptx")
    assert r["figures_checked"] == r["figures_matched"] == sum(s["figures_checked"] for s in r["per_slide"])
    assert r["chart_points_checked"] == r["chart_points_data"] + r["chart_points_threshold"] == 84
    assert (r["chart_points_data"], r["chart_points_threshold"]) == (60, 24)
    assert [s["key"] for s in r["per_slide"]] == list(BY_SLIDE)
    assert r["slides"] == r["slides_on_master_layout"] == 7 and r["picture_shapes"] == 0
    assert r["dbt_tests_passed"] == r["dbt_tests"] and r["dbt_models_built"] == 3
    assert r["builds_identical"] is True
    fresh = r["fresh_checkout"]
    assert fresh["verify_line"] == f"verify: {r['figures_checked']} of {r['figures_checked']} figures match"
    assert fresh["distinct_deck_sha256"] == [r["deck_sha256"]]
    assert fresh["min_seconds"] <= fresh["median_seconds"] <= fresh["max_seconds"]


def test_readme_results_table_uses_results_json():
    readme = (ROOT / "README.md").read_text()
    r = RESULTS
    assert "--checkout-runs" in readme
    assert f"{r['figures_matched']} of {r['figures_checked']} match" in readme
    total_ms = f"{r['median_seconds']['total_s'] * 1000:,.1f} ms"
    assert total_ms in readme
    assert f"{r['fresh_checkout']['median_seconds']:.2f} s" in readme
    for s in r["per_slide"]:
        row = re.search(rf"^\| {s['index']} {s['key']} \|(.*)\|$", readme, re.M)
        assert row, s["key"]
        cells = [c.strip() for c in row.group(1).split("|")]
        assert cells == [str(s["text_figures"]), str(s["table_cells"]), str(s["chart_points"]),
                         f"{s['figures_matched']} of {s['figures_checked']}"]
