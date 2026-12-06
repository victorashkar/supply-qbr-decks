"""The per-slide verify report and its JSON form.

Counts are the ones worked out by hand in test_render_verify for the
synthetic 2024Q4 fixture deck, split by kind of figure:

  slide       text  cells  points  total
  summary        9     15       0     24
  demand         3      4      12     19
  inventory      4      8      24     36
  freight        3      4      12     19
  pressure       9      4      36     49
  watch          8      0       0      8
  method         6      6       0     12
  deck          42     41      84    167
"""

import json
from pathlib import Path

import jsonschema
import pytest
from pptx import Presentation

from supply_qbr.cli import main
from supply_qbr.content import build_content
from supply_qbr.render import render_deck
from supply_qbr.verify import CELL, POINT, TEXT, SlideReport, percent, verify_deck
from tests.conftest import PROV
from tests.test_cli import _data_dir

SCHEMA = json.loads((Path(__file__).parents[1] / "docs" / "verify-report.schema.json").read_text())

BY_SLIDE = {
    "summary": (9, 15, 0),
    "demand": (3, 4, 12),
    "inventory": (4, 8, 24),
    "freight": (3, 4, 12),
    "pressure": (9, 4, 36),
    "watch": (8, 0, 0),
    "method": (6, 6, 0),
}


@pytest.fixture()
def built(full_wh, tmp_path):
    deck = build_content(full_wh, "2024Q4", PROV)
    path = render_deck(deck, tmp_path / "deck.pptx")
    return full_wh, deck, path


def test_percent_rounds_to_one_decimal_and_is_none_when_nothing_checked():
    assert percent(167, 167) == 100.0
    assert percent(166, 167) == 99.4  # 99.401...
    assert percent(1, 3) == 33.3
    assert percent(0, 0) is None


def test_slide_report_counts_each_kind_once():
    rep = SlideReport(1, "summary")
    rep.check(True, "a", TEXT)
    rep.check(False, "b", CELL)
    rep.check(True, "c", POINT)
    rep.check(True, "d", POINT)
    assert (rep.text_figures, rep.table_cells, rep.chart_points) == (1, 1, 2)
    assert (rep.checked, rep.matched, rep.errors) == (4, 3, ["b"])
    assert rep.to_dict()["percent_matched"] == 75.0
    assert rep.to_dict()["ok"] is False
    with pytest.raises(ValueError):
        rep.check(True, "e", "picture")


def test_clean_report_matches_hand_counts_and_schema(built):
    wh, deck, path = built
    data = verify_deck(path, wh, deck).to_dict()
    jsonschema.validate(data, SCHEMA)
    assert [s["key"] for s in data["slides"]] == list(BY_SLIDE)
    for s in data["slides"]:
        text, cells, points = BY_SLIDE[s["key"]]
        assert (s["text_figures"], s["table_cells"], s["chart_points"]) == (text, cells, points)
        assert s["figures_checked"] == s["figures_matched"] == text + cells + points
        assert s["percent_matched"] == 100.0 and s["ok"] and s["errors"] == []
    assert (data["text_figures"], data["table_cells"], data["chart_points"]) == (42, 41, 84)
    assert data["figures_checked"] == data["figures_matched"] == 167
    assert data["percent_matched"] == 100.0
    assert data["quarter"] == "2024Q4"
    assert data["ok"] is True and data["error_count"] == 0 and data["errors"] == []


def test_tampered_cell_shows_on_its_slide_only(built):
    wh, deck, path = built
    prs = Presentation(path)
    table = next(s for s in prs.slides[0].shapes if s.name == "Table").table
    table.cell(1, 2).text = "+2.7%"
    prs.save(path)
    data = verify_deck(path, wh, deck).to_dict()
    jsonschema.validate(data, SCHEMA)
    summary = data["slides"][0]
    assert summary["figures_checked"] == 24 and summary["figures_matched"] == 23
    assert summary["percent_matched"] == 95.8  # 23 / 24 = 95.83...
    assert summary["ok"] is False and len(summary["errors"]) == 1
    assert "cell (1,2)" in summary["errors"][0]
    assert all(s["ok"] for s in data["slides"][1:])
    assert data["figures_matched"] == 166 and data["percent_matched"] == 99.4
    assert data["ok"] is False and data["error_count"] == 1
    # The slide's error is listed under the slide, not repeated at deck level.
    assert data["errors"] == []


def test_wrong_quarter_is_a_deck_level_error(built):
    wh, deck, path = built
    prs = Presentation(path)
    prs.core_properties.subject = "2024Q3"
    prs.save(path)
    data = verify_deck(path, wh, deck).to_dict()
    jsonschema.validate(data, SCHEMA)
    assert data["figures_matched"] == data["figures_checked"] == 167
    assert data["ok"] is False and data["error_count"] == 1
    assert data["errors"] == ["deck is for '2024Q3', expected '2024Q4'"]


def test_schema_rejects_a_missing_or_extra_key(built):
    wh, deck, path = built
    data = verify_deck(path, wh, deck).to_dict()
    del data["slides"][0]["chart_points"]
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(data, SCHEMA)
    data = verify_deck(path, wh, deck).to_dict()
    data["figures"] = 167
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(data, SCHEMA)


def test_cli_verify_writes_json(tmp_path, monkeypatch, capsys):
    data_dir = _data_dir(tmp_path, monkeypatch)
    out = tmp_path / "out"
    assert main(["build", "--data", str(data_dir), "--out", str(out)]) == 0
    report = tmp_path / "reports" / "verify.json"
    deck = out / "supply-qbr-2024Q4.pptx"
    assert main(["verify", str(deck), "--data", str(data_dir), "--json", str(report)]) == 0
    printed = capsys.readouterr().out
    assert "slide 3 inventory: 36 of 36 figures (4 text, 8 table cells, 24 chart points)" in printed
    assert f"wrote {report}" in printed
    data = json.loads(report.read_text())
    jsonschema.validate(data, SCHEMA)
    assert data["deck"] == str(deck)
    assert data["figures_checked"] == 167 and data["percent_matched"] == 100.0


def test_cli_writes_json_for_a_failing_deck_and_exits_1(tmp_path, monkeypatch):
    data_dir = _data_dir(tmp_path, monkeypatch)
    out = tmp_path / "out"
    assert main(["build", "--data", str(data_dir), "--out", str(out)]) == 0
    deck = out / "supply-qbr-2024Q4.pptx"
    prs = Presentation(deck)
    prs.slides[2].shapes.title.text_frame.text = "Ratio fell to 1.25 months of sales"
    prs.save(deck)
    report = tmp_path / "verify.json"
    assert main(["verify", str(deck), "--data", str(data_dir), "--json", str(report)]) == 1
    data = json.loads(report.read_text())
    jsonschema.validate(data, SCHEMA)
    assert data["ok"] is False
    inventory = data["slides"][2]
    assert inventory["ok"] is False
    assert any("1.25" in e for e in inventory["errors"])
