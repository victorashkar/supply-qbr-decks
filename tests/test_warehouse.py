from pathlib import Path

import pytest

from supply_qbr.warehouse import (
    IncompleteQuarterError,
    Warehouse,
    quarter_label,
    shift_quarter,
)

FIXTURE = Path(__file__).parent / "fixtures" / "synthetic_monthly.csv"


@pytest.fixture(scope="module")
def wh():
    return Warehouse.from_csv(FIXTURE)


def test_quarter_average_and_qoq_by_hand(wh):
    q2 = wh.quarter("ISRATIO", "2024Q2")
    # Q2 2024: (1.36 + 1.38 + 1.40) / 3 = 4.14 / 3 = 1.38
    assert q2.avg_value == pytest.approx(1.38)
    # Q1 2024: (1.30 + 1.32 + 1.34) / 3 = 1.32; change 1.38 - 1.32 = 0.06
    assert q2.prev_q_value == pytest.approx(1.32)
    assert q2.qoq_diff == pytest.approx(0.06)
    # 0.06 / 1.32 = 0.0454545... -> 4.545%
    assert q2.qoq_pct == pytest.approx(4.5454545, rel=1e-6)


def test_year_over_year_by_hand(wh):
    q2 = wh.quarter("ISRATIO", "2024Q2")
    # Q2 2023: (1.20 + 1.20 + 1.23) / 3 = 3.63 / 3 = 1.21
    assert q2.prev_y_value == pytest.approx(1.21)
    assert q2.yoy_diff == pytest.approx(0.17)
    # 0.17 / 1.21 = 0.140495... -> 14.05%
    assert q2.yoy_pct == pytest.approx(14.0495868, rel=1e-6)


def test_level_series_percent_change_by_hand(wh):
    q2 = wh.quarter("AMTMNO", "2024Q2")
    # Q1 = 510,000 and Q2 = 540,000; 30,000 / 510,000 = 5.882%
    assert q2.avg_value == pytest.approx(540000)
    assert q2.qoq_pct == pytest.approx(5.8823529, rel=1e-6)


def test_gap_gives_no_change_instead_of_wrong_comparison(wh):
    # 2023Q3 and Q4 are missing, so Q1 2024 has no previous quarter.
    q1 = wh.quarter("ISRATIO", "2024Q1")
    assert q1.prev_q_value is None and q1.qoq_pct is None


def test_incomplete_quarter_is_refused(wh):
    # Only July 2024 exists for Q3.
    with pytest.raises(IncompleteQuarterError, match="1 of 3 months"):
        wh.quarter("ISRATIO", "2024Q3")


def test_latest_complete_quarter_ignores_partial_quarter(wh):
    assert wh.latest_complete_quarter(["ISRATIO", "AMTMNO"]) == "2024Q2"


def test_history_is_oldest_first(wh):
    assert [r.quarter for r in wh.history("AMTMNO", "2024Q2", 2)] == ["2024Q1", "2024Q2"]


def test_quarter_helpers():
    assert shift_quarter("2024Q1", -1) == "2023Q4"
    assert shift_quarter("2023Q4", 4) == "2024Q4"
    assert quarter_label("2026Q3") == "Q3 2026"


def test_history_values_by_hand(wh):
    rows = wh.history("ISRATIO", "2024Q2", 2)
    # Q1 2024: (1.30 + 1.32 + 1.34) / 3 = 1.32; Q2 2024: (1.36 + 1.38 + 1.40) / 3 = 1.38
    assert [r.avg_value for r in rows] == pytest.approx([1.32, 1.38])
    assert rows[1].qoq_diff == pytest.approx(0.06)


def test_history_refuses_gap_inside_range(wh):
    # 2023Q2 and 2024Q2 are both complete, but 2023Q3 and 2023Q4 have no months.
    # Five quarters back from 2024Q2 starts at 2023Q2, so the gap sits inside
    # the range and the oldest missing quarter is named.
    with pytest.raises(IncompleteQuarterError, match=r"ISRATIO 2023Q3 has 0 of 3 months"):
        wh.history("ISRATIO", "2024Q2", 5)


def test_history_refuses_incomplete_last_quarter(wh):
    # 2024Q2 is complete but 2024Q3 has only July.
    with pytest.raises(IncompleteQuarterError, match=r"ISRATIO 2024Q3 has 1 of 3 months"):
        wh.history("ISRATIO", "2024Q3", 2)


def test_history_refuses_range_before_the_data(wh):
    # AMTMNO starts in January 2024, so 2023Q4 has nothing.
    with pytest.raises(IncompleteQuarterError, match=r"AMTMNO 2023Q4 has 0 of 3 months"):
        wh.history("AMTMNO", "2024Q2", 3)


def test_history_needs_at_least_one_quarter(wh):
    with pytest.raises(ValueError, match="at least one quarter"):
        wh.history("ISRATIO", "2024Q2", 0)


def test_history_matches_quarter_by_quarter(full_wh):
    # The one-query history must return exactly the rows that twelve
    # single-quarter lookups return, for every series on the deck.
    for sid in ["AMTMNO", "ISRATIO", "RETAILIRSA", "TSIFRGHT", "GSCPI"]:
        one_query = full_wh.history(sid, "2024Q4", 12)
        per_quarter = [full_wh.quarter(sid, shift_quarter("2022Q1", i)) for i in range(12)]
        assert one_query == per_quarter
