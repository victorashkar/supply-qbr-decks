"""The threshold study: hand-checked counts on small inputs, and the
committed report must be what the code gives on the committed extract."""
from __future__ import annotations

from pathlib import Path

import pytest

from supply_qbr import findings
from supply_qbr.cli import STUDY_COMMAND, main
from supply_qbr.study import (
    cutoff_row,
    direction,
    on_hundredths_grid,
    quartiles,
    report_markdown,
    run_study,
    scaled_thresholds,
    study_series,
    watch_counts,
)
from supply_qbr.warehouse import QuarterRow, Warehouse

ROOT = Path(__file__).resolve().parents[1]
EXTRACT = ROOT / "data" / "extract" / "monthly.csv"
REPORT = ROOT / "docs" / "threshold-study.md"


def row(series, quarter, avg, qoq_diff=None, qoq_pct=None):
    return QuarterRow(series, quarter, avg, None, qoq_diff, qoq_pct, None, None, None)


def test_direction_matches_the_findings_rule_at_the_boundary():
    # Exactly the cutoff is a move, just under it is flat, as in findings._direction.
    for value in (1.0, 0.999, -1.0, -0.999, 0.0, None):
        assert direction(value, 1.0) == findings._direction(value, 1.0)
    assert direction(1.0, 1.0) == "up"
    assert direction(-0.999, 1.0) == "flat"


def test_cutoff_row_hand_count():
    # Directions at cutoff 1: unknown, up, up, flat, down, down, flat.
    # Moves followed by a known quarter: up->up, up->flat, down->down,
    # down->flat = 4; same direction 2 of them.
    r = cutoff_row([None, 2.0, 1.5, -0.2, -3.0, -1.0, 0.5], 1.0)
    assert (r.up, r.flat, r.down) == (2, 2, 2)
    assert (r.moves_followed, r.same_next) == (4, 2)
    # Chance: (2^2 + 2^2) / (6 * 4) = 8 / 24.
    assert r.chance == pytest.approx(1 / 3)


def test_cutoff_row_with_no_moves_has_no_chance():
    r = cutoff_row([0.1, -0.1], 1.0)
    assert (r.up, r.flat, r.down, r.moves_followed) == (0, 2, 0, 0)
    assert r.chance is None


def test_quartiles_inclusive_method():
    # 1..5: ranks 2, 3, 4 exactly. 1..4: 1.75, 2.5, 3.25 (linear between ranks).
    assert quartiles([5, 1, 3, 2, 4]) == (2, 3, 4)
    assert quartiles([1, 2, 3, 4]) == (1.75, 2.5, 3.25)


def test_study_series_by_hand():
    rows = [
        row("AMTMNO", "2019Q4", 100.0),
        row("AMTMNO", "2020Q1", 102.0, qoq_pct=2.0),
        row("AMTMNO", "2020Q2", 90.0, qoq_pct=-12.0),
        row("AMTMNO", "2020Q3", 90.45, qoq_pct=0.5),
        row("AMTMNO", "2020Q4", 91.0, qoq_pct=-3.0),
        row("AMTMNO", "2021Q1", 92.0, qoq_pct=1.0),
        row("AMTMNO", "2021Q2", 95.0, qoq_pct=4.0),
    ]
    s = study_series(rows, "qoq_pct", "level_move_pct", (1.0, 5.0))
    assert (s.first, s.last, s.n) == ("2020Q1", "2021Q2", 6)
    # |changes| sorted: 0.5, 1, 2, 3, 4, 12. Ranks at 1.25, 2.5, 3.75 (0-based):
    # 1 + 0.25 * 1, 2 + 0.5 * 1, 3 + 0.75 * 1.
    assert s.q_all == pytest.approx((1.25, 2.5, 3.75))
    # Without 2020: 1 and 4, median 2.5.
    assert s.n_no_shock == 2
    assert s.q_no_shock[1] == pytest.approx(2.5)
    used = s.rows[0]
    # At 1%: up, down, flat, down, up, up.
    assert (used.up, used.flat, used.down) == (3, 1, 2)
    # Moves followed: up->down, down->flat, down->up, up->up = 4, same 1.
    assert (used.moves_followed, used.same_next) == (4, 1)
    assert s.flat_share == pytest.approx(1 / 6)
    # At 5% only the -12 is a move, and nothing follows it the same way.
    assert (s.rows[1].up, s.rows[1].flat, s.rows[1].down) == (0, 5, 1)
    assert (s.rows[1].moves_followed, s.rows[1].same_next) == (1, 0)


def test_study_series_refuses_a_gap():
    rows = [row("AMTMNO", "2019Q4", 1.0), row("AMTMNO", "2020Q2", 1.0, qoq_pct=None)]
    with pytest.raises(ValueError, match="gap"):
        study_series(rows, "qoq_pct", "level_move_pct", (1.0,))


def test_scaled_thresholds_restores_on_error():
    before = dict(findings.THRESHOLDS)
    with pytest.raises(RuntimeError):
        with scaled_thresholds(2.0):
            assert findings.THRESHOLDS["ratio_move"] == pytest.approx(0.02)
            raise RuntimeError
    assert findings.THRESHOLDS == before


def _watch_hist():
    # Ratio up 0.015 in Q2 and Q3, orders -2% in Q3, freight flat, GSCPI 1.5.
    qs = ("2024Q1", "2024Q2", "2024Q3")
    return {
        "ISRATIO": [row("ISRATIO", qs[0], 1.37), row("ISRATIO", qs[1], 1.385, qoq_diff=0.015),
                    row("ISRATIO", qs[2], 1.40, qoq_diff=0.015)],
        "AMTMNO": [row("AMTMNO", qs[0], 500.0), row("AMTMNO", qs[1], 500.0, qoq_pct=0.0),
                   row("AMTMNO", qs[2], 490.0, qoq_pct=-2.0)],
        "TSIFRGHT": [row("TSIFRGHT", q, 130.0, qoq_pct=0.0 if i else None) for i, q in enumerate(qs)],
        "GSCPI": [row("GSCPI", q, 1.5) for q in qs],
    }


def test_watch_counts_by_hand():
    out = watch_counts(_watch_hist())
    # 2024Q1 has no quarter before it, so only Q2 and Q3 are usable.
    assert out["quarters"] == ["2024Q2", "2024Q3"]
    used = out["fired"][1.0]
    # Ratio up two quarters needs Q2 and Q3 both >= 0.01: only at Q3.
    assert used["watch_ratio_up_two_quarters"] == ["2024Q3"]
    assert used["watch_stock_building_orders_falling"] == ["2024Q3"]
    assert used["watch_freight_down_two_quarters"] == []
    assert used["watch_gscpi_high"] == ["2024Q2", "2024Q3"]
    # Doubled: ratio cutoff 0.02 > 0.015, GSCPI cutoff 2.0 > 1.5; nothing fires.
    assert all(v == [] for v in out["fired"][2.0].values())
    # Halved: freight cutoff 0.5% still above 0, so freight stays quiet.
    assert out["fired"][0.5]["watch_freight_down_two_quarters"] == []
    assert findings.THRESHOLDS["ratio_move"] == 0.01


def test_on_hundredths_grid():
    assert on_hundredths_grid([row("ISRATIO", "2024Q1", (1.37 + 1.38 + 1.38) / 3)])
    assert not on_hundredths_grid([row("ISRATIO", "2024Q1", 1.3712)])


@pytest.fixture(scope="module")
def extract_wh():
    return Warehouse.from_csv(EXTRACT)


def test_committed_report_matches_the_code(extract_wh):
    assert report_markdown(run_study(extract_wh), STUDY_COMMAND) == REPORT.read_text(encoding="utf-8")


def test_extract_facts_quoted_in_the_docs(extract_wh):
    """Hand-checked against data/extract/monthly.csv: the numbers the README
    and docs/HOW_IT_WORKS.md quote from the study."""
    study = run_study(extract_wh)
    ratio, orders, freight = study.series
    assert ratio.n == orders.n == freight.n == 34
    assert (ratio.rows[1].flat, orders.rows[1].flat, freight.rows[1].flat) == (11, 9, 18)
    assert round(freight.q_all[1], 2) == 0.99
    assert (orders.rows[1].same_next, orders.rows[1].moves_followed) == (15, 24)
    assert (freight.rows[1].same_next, freight.rows[1].moves_followed) == (3, 15)
    assert study.ratio_on_grid
    assert len(study.pressure.high) == 13
    fired = study.watch["fired"][1.0]
    assert fired["watch_freight_down_two_quarters"] == ["2020Q1", "2020Q2"]
    assert len(fired["watch_gscpi_high"]) == 13


def test_cli_study_prints_and_writes(extract_wh, tmp_path, capsys):
    db = extract_wh.db_path
    assert main(["study", "--db", str(db)]) == 0
    assert capsys.readouterr().out.startswith("# Threshold study")
    out = tmp_path / "s.md"
    assert main(["study", "--db", str(db), "--out", str(out)]) == 0
    assert out.read_text(encoding="utf-8") == REPORT.read_text(encoding="utf-8")
