"""The dbt project builds the warehouse, and its schema tests reject bad data."""

import json
import shutil
from pathlib import Path

import duckdb
import pytest

from supply_qbr.dbt_build import (
    DBT_PROJECT_DIR,
    DbtBuildError,
    run_dbt_build,
    summarize_run_results,
)
from supply_qbr.warehouse import Warehouse
from tests.conftest import FIXTURES

ROOT = Path(__file__).resolve().parent.parent

# Tests declared in dbt/models/schema.yml, counted by hand:
#   stg_monthly       unique (series_id, month); series_id not_null and
#                     accepted_values; month not_null; value not_null and
#                     5 per-series ranges                              = 10
#   quarterly         unique (series_id, quarter); three months per
#                     quarter; series_id, quarter, qidx not_null; qtr
#                     not_null and accepted_values; avg_value not_null
#                     and 5 per-series ranges                          = 13
#   quarter_coverage  unique (series_id, quarter); n_months not_null and
#                     accepted_values                                  =  3
EXPECTED_TESTS = 26


def test_dbt_build_on_committed_extract_passes_every_test(tmp_path):
    summary = run_dbt_build(ROOT / "data" / "extract" / "monthly.csv", tmp_path / "wh.duckdb")
    assert (summary.models, summary.models_ok) == (3, 3)
    assert (summary.tests, summary.tests_passed) == (EXPECTED_TESTS, EXPECTED_TESTS)
    assert summary.summary_line() == "dbt build: 3 of 3 models built, 26 of 26 dbt tests passed"


def test_dbt_output_holds_the_quarterly_rollup(tmp_path):
    db = tmp_path / "wh.duckdb"
    run_dbt_build(FIXTURES / "synthetic_monthly.csv", db)
    con = duckdb.connect(str(db), read_only=True)
    # ISRATIO Q2 2024: (1.36 + 1.38 + 1.40) / 3 = 1.38, straight from the table dbt wrote.
    (avg,) = con.execute(
        "SELECT avg_value FROM quarterly WHERE series_id = 'ISRATIO' AND quarter = '2024Q2'"
    ).fetchone()
    assert avg == pytest.approx(1.38)
    # Q3 2024 has only July, so it is in quarter_coverage but not in quarterly.
    assert con.execute(
        "SELECT n_months FROM quarter_coverage WHERE series_id = 'ISRATIO' AND quarter = '2024Q3'"
    ).fetchone() == (1,)
    assert con.execute(
        "SELECT count(*) FROM quarterly WHERE quarter = '2024Q3'"
    ).fetchone() == (0,)


def _edited_fixture(tmp_path, old, new):
    text = (FIXTURES / "synthetic_monthly.csv").read_text()
    assert old in text
    csv = tmp_path / "monthly.csv"
    csv.write_text(text.replace(old, new))
    return csv


def test_value_in_wrong_unit_fails_the_series_range(tmp_path):
    # New orders typed in $ billions (530.0) instead of $ millions (530,000).
    csv = _edited_fixture(tmp_path, "AMTMNO,2024-04-01,530000", "AMTMNO,2024-04-01,530.0")
    with pytest.raises(DbtBuildError, match="value_in_range_for_series_stg_monthly_value.*AMTMNO"):
        run_dbt_build(csv, tmp_path / "wh.duckdb")


def test_duplicate_month_fails_unique_series_month(tmp_path):
    text = (FIXTURES / "synthetic_monthly.csv").read_text()
    csv = tmp_path / "monthly.csv"
    csv.write_text(text + "ISRATIO,2024-04-01,1.36\n")
    with pytest.raises(DbtBuildError, match="unique_combination_stg_monthly_series_id__month"):
        run_dbt_build(csv, tmp_path / "wh.duckdb")


def test_unknown_series_fails_accepted_values(tmp_path):
    text = (FIXTURES / "synthetic_monthly.csv").read_text()
    csv = tmp_path / "monthly.csv"
    csv.write_text(text + "PAYEMS,2024-04-01,158000\n")
    with pytest.raises(DbtBuildError, match="accepted_values_stg_monthly_series_id"):
        run_dbt_build(csv, tmp_path / "wh.duckdb")


def test_three_months_test_catches_a_rollup_that_keeps_partial_quarters(tmp_path):
    """Break the rollup's complete-quarter filter and the custom test must fail."""
    project = tmp_path / "dbt"
    shutil.copytree(DBT_PROJECT_DIR, project, ignore=shutil.ignore_patterns("target", "logs"))
    model = project / "models" / "marts" / "quarterly.sql"
    sql = model.read_text()
    assert "WHERE n_months = 3" in sql
    model.write_text(sql.replace("WHERE n_months = 3", "WHERE n_months >= 1"))
    # synthetic_monthly.csv has only July for ISRATIO Q3 2024.
    with pytest.raises(DbtBuildError, match="three_months_per_quarter_quarterly"):
        run_dbt_build(FIXTURES / "synthetic_monthly.csv", tmp_path / "wh.duckdb", project_dir=project)


def test_summarize_run_results_counts_models_and_tests(tmp_path):
    path = tmp_path / "run_results.json"
    path.write_text(json.dumps({"results": [
        {"unique_id": "model.supply_qbr.stg_monthly", "status": "success"},
        {"unique_id": "model.supply_qbr.quarterly", "status": "skipped"},
        {"unique_id": "test.supply_qbr.not_null_stg_monthly_value.abc", "status": "pass"},
        {"unique_id": "test.supply_qbr.unique_combination_x.def", "status": "fail", "failures": 2},
    ]}))
    s = summarize_run_results(path)
    assert (s.models, s.models_ok, s.tests, s.tests_passed) == (2, 1, 2, 1)
    assert not s.ok
    assert s.failures == ("model quarterly: skipped", "test unique_combination_x: fail (2 rows)")


def test_warehouse_refuses_a_file_dbt_did_not_build(tmp_path):
    with pytest.raises(FileNotFoundError, match="run dbt build"):
        Warehouse(tmp_path / "missing.duckdb")
    other = tmp_path / "other.duckdb"
    duckdb.connect(str(other)).execute("CREATE TABLE monthly (x INT)").close()
    with pytest.raises(ValueError, match="no quarter_coverage, quarterly table"):
        Warehouse(other)


def test_warehouse_from_csv_keeps_the_dbt_summary():
    wh = Warehouse.from_csv(FIXTURES / "synthetic_full.csv")
    assert wh.dbt_summary.tests_passed == EXPECTED_TESTS
