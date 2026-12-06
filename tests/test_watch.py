"""Risks and watch list slide on two synthetic fixtures.

synthetic_full.csv triggers no watch rule at Q4 2024; synthetic_watch.csv is
built so all four trigger at Q4 2024 (values in fixtures/README.md).
"""

import pytest
from pptx import Presentation

from supply_qbr.content import build_content
from supply_qbr.render import render_deck
from supply_qbr.verify import verify_deck
from supply_qbr.warehouse import Warehouse
from tests.conftest import FIXTURES, PROV


@pytest.fixture(scope="module")
def watch_wh():
    return Warehouse.from_csv(FIXTURES / "synthetic_watch.csv")


@pytest.fixture()
def built(watch_wh, tmp_path):
    deck = build_content(watch_wh, "2024Q4", PROV)
    return watch_wh, deck, render_deck(deck, tmp_path / "watch.pptx")


def _watch(deck):
    return next(s for s in deck.slides if s.key == "watch")


def _table(path):
    slide = Presentation(path).slides[5]
    return next(s for s in slide.shapes if s.name == "Table").table


def test_all_four_rules_trigger_with_hand_checked_readings(watch_wh):
    slide = _watch(build_content(watch_wh, "2024Q4", PROV))
    # The four rule names joined (143 characters) need three lines at 26 pt
    # in the 12.33 x 1.0 in headline box, which holds two; the table names
    # them, so the headline gives the count.
    assert slide.headline == "Watch next after Q4 2024: 4 of 4 watch rules triggered"
    assert slide.table.header == ["Watch item", "Reading", "Quarter", "Value", "Trigger"]
    assert slide.table.rows == [
        # Ratio 1.30 -> 1.32 -> 1.35: +0.02 then +0.03 points.
        ["Stock building as orders fall", "Inventories/sales QoQ", "Q3 2024", "+0.02", "+0.01 or more"],
        ["Stock building as orders fall", "Inventories/sales QoQ", "Q4 2024", "+0.03", "+0.01 or more"],
        # Orders 600,000 -> 588,000: -12,000 / 600,000 = -2.0%.
        ["Stock building as orders fall", "New orders QoQ", "Q4 2024", "-2.0%", "-1.0% or lower"],
        ["Inventory ratio up two quarters", "Inventories/sales QoQ", "Q3 2024", "+0.02", "+0.01 or more"],
        ["Inventory ratio up two quarters", "Inventories/sales QoQ", "Q4 2024", "+0.03", "+0.01 or more"],
        # Freight 200 -> 196 = -2.0%; 196 -> 191.1 = -4.9 / 196 = -2.5%.
        ["Freight down two quarters", "Freight index QoQ", "Q3 2024", "-2.0%", "-1.0% or lower"],
        ["Freight down two quarters", "Freight index QoQ", "Q4 2024", "-2.5%", "-1.0% or lower"],
        # GSCPI 1.25 in Q4 2024 is above +1.0.
        ["Supply chain pressure high", "GSCPI average", "Q4 2024", "1.25", "above +1.0"],
    ]
    assert slide.bullets[0] == "4 of 4 written rules triggered. The rules:"
    assert len(slide.evidence) == 8


def test_no_rule_triggered_slide_has_no_table(full_wh, tmp_path):
    deck = build_content(full_wh, "2024Q4", PROV)
    slide = _watch(deck)
    assert slide.headline == "No rule triggered in Q4 2024: nothing on the watch list this quarter"
    assert slide.table is None and slide.evidence == []
    assert slide.bullets[0] == "0 of 4 written rules triggered. The rules:"
    path = render_deck(deck, tmp_path / "empty.pptx")
    shapes = {s.name: s for s in Presentation(path).slides[5].shapes}
    assert "Table" not in shapes
    assert "No rule triggered" in shapes["Title 1"].text_frame.text
    assert verify_deck(path, full_wh, deck).ok


def test_triggered_watch_slide_verifies_and_counts_figures(built):
    wh, deck, path = built
    report = verify_deck(path, wh, deck)
    assert report.ok, report.errors
    watch = report.slides[5]
    # Text: headline "4", "4"; bullet "4", "4"; the five rule thresholds; date
    # = 10. Table: 8 rows x (Value, Trigger) = 16; Reading and Quarter cells
    # are labels.
    assert watch.checked == 10 + 16


def test_edited_watch_value_is_caught_twice(built):
    wh, deck, path = built
    prs = Presentation(path)
    next(s for s in prs.slides[5].shapes if s.name == "Table").table.cell(8, 3).text = "1.52"
    prs.save(path)
    errors = verify_deck(path, wh, deck).slides[5].errors
    assert "slide 6 cell (8,3): '1.52' != '1.25'" in errors
    assert any("watch row 8 (GSCPI 2024Q4 avg_value): value cell '1.52'" in e for e in errors)


def test_edited_trigger_cell_is_caught(built):
    wh, deck, path = built
    prs = Presentation(path)
    next(s for s in prs.slides[5].shapes if s.name == "Table").table.cell(6, 4).text = "-2.0% or lower"
    prs.save(path)
    errors = verify_deck(path, wh, deck).slides[5].errors
    assert any("watch row 6" in e and "trigger cell" in e for e in errors)


def test_deck_built_on_other_data_fails_the_threshold_retest(built, tmp_path):
    """A watch list kept from older data no longer matches revised numbers."""
    _, deck, path = built
    revised = (FIXTURES / "synthetic_watch.csv").read_text().replace(
        "GSCPI,2024-10-01,1.25", "GSCPI,2024-10-01,0.95"
    )
    csv = tmp_path / "revised.csv"
    csv.write_text(revised)
    # GSCPI Q4 2024 is now (0.95 + 1.25 + 1.25) / 3 = 1.15: still above +1.0
    # but the Value cell 1.25 no longer matches.
    errors = verify_deck(path, Warehouse.from_csv(csv), deck).slides[5].errors
    assert any("value cell '1.25' != data 1.15" in e for e in errors)
    csv.write_text(revised.replace("GSCPI,2024-11-01,1.25", "GSCPI,2024-11-01,0.5")
                   .replace("GSCPI,2024-12-01,1.25", "GSCPI,2024-12-01,0.5"))
    # Now (0.95 + 0.5 + 0.5) / 3 = 0.65, under the threshold.
    errors = verify_deck(path, Warehouse.from_csv(csv), deck).slides[5].errors
    assert any("does not meet above +1.0" in e for e in errors)


def test_table_added_to_empty_watch_list_is_caught(full_wh, tmp_path):
    deck = build_content(full_wh, "2024Q4", PROV)
    path = render_deck(deck, tmp_path / "empty.pptx")
    prs = Presentation(path)
    frame = prs.slides[5].shapes.add_table(2, 2, 0, 0, 100, 100)
    frame.name = "Table"
    prs.save(path)
    errors = verify_deck(path, full_wh, deck).slides[5].errors
    assert "slide 6: empty watch list should have no table" in errors
