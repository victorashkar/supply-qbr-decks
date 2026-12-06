import shutil

from supply_qbr.cli import main
from tests.conftest import FIXTURES


def _data_dir(tmp_path, monkeypatch):
    # build and verify write the dbt-built DuckDB file to build/ under the
    # working directory; keep it inside tmp_path.
    monkeypatch.chdir(tmp_path)
    d = tmp_path / "data"
    d.mkdir()
    shutil.copy(FIXTURES / "synthetic_full.csv", d / "monthly.csv")
    shutil.copy(FIXTURES / "provenance.json", d / "provenance.json")
    return d


def test_build_latest_then_verify(tmp_path, monkeypatch, capsys):
    data = _data_dir(tmp_path, monkeypatch)
    out = tmp_path / "out"
    assert main(["build", "--data", str(data), "--out", str(out)]) == 0
    assert (out / "supply-qbr-2024Q4.pptx").exists()
    assert main(["verify", str(out / "supply-qbr-2024Q4.pptx"), "--data", str(data)]) == 0
    printed = capsys.readouterr().out
    # build and verify each ran dbt build first (26 tests, see test_dbt).
    assert printed.count("dbt build: 3 of 3 models built, 26 of 26 dbt tests passed") == 2
    # 147 on the first five slides + 8 on the empty watch list + 12 on the
    # method and sources slide (see test_render_verify).
    assert "verify: 167 of 167 figures match" in printed
    assert "slide 6 watch: 8 of 8 figures" in printed
    assert "slide 7 method: 12 of 12 figures" in printed


def test_incomplete_quarter_exits_with_error(tmp_path, monkeypatch, capsys):
    data = _data_dir(tmp_path, monkeypatch)
    code = main(["build", "--quarter", "2025Q1", "--data", str(data), "--out", str(tmp_path)])
    assert code == 2
    assert "0 of 3 months" in capsys.readouterr().err


def test_verify_reads_a_prebuilt_dbt_file(tmp_path, monkeypatch, capsys):
    data = _data_dir(tmp_path, monkeypatch)
    out = tmp_path / "out"
    assert main(["build", "--data", str(data), "--out", str(out)]) == 0
    db = tmp_path / "build" / "warehouse.duckdb"
    assert db.exists()
    capsys.readouterr()
    assert main(["verify", str(out / "supply-qbr-2024Q4.pptx"), "--data", str(data), "--db", str(db)]) == 0
    printed = capsys.readouterr().out
    assert "dbt build:" not in printed
    assert "verify: 167 of 167 figures match" in printed


def test_missing_db_file_exits_with_error(tmp_path, monkeypatch, capsys):
    data = _data_dir(tmp_path, monkeypatch)
    code = main(["build", "--data", str(data), "--db", str(tmp_path / "none.duckdb")])
    assert code == 2
    assert "run dbt build" in capsys.readouterr().err


def test_dbt_report_prints_counts_and_fails_on_a_failed_test(tmp_path, capsys):
    import json

    path = tmp_path / "run_results.json"
    path.write_text(json.dumps({"results": [
        {"unique_id": "model.supply_qbr.quarterly", "status": "success"},
        {"unique_id": "test.supply_qbr.not_null_quarterly_quarter.a1", "status": "pass"},
        {"unique_id": "test.supply_qbr.three_months_per_quarter_quarterly.b2", "status": "fail", "failures": 1},
    ]}))
    assert main(["dbt-report", str(path)]) == 1
    printed = capsys.readouterr().out
    assert "dbt build: 1 of 1 models built, 1 of 2 dbt tests passed" in printed
    assert "three_months_per_quarter_quarterly: fail (1 rows)" in printed


def test_build_all_runs_dbt_once_and_drops_a_repeated_quarter(tmp_path, monkeypatch, capsys):
    # On the synthetic fixture "latest" is 2024Q4, so the list names one deck.
    data = _data_dir(tmp_path, monkeypatch)
    out = tmp_path / "out"
    assert main(["build-all", "--quarters", "2024Q4,latest", "--data", str(data), "--out", str(out)]) == 0
    assert sorted(p.name for p in out.iterdir()) == ["supply-qbr-2024Q4.pptx"]
    printed = capsys.readouterr().out
    assert printed.count("dbt build: 3 of 3 models built") == 1
    assert "verify: 167 of 167 figures match" in printed
    assert "build-all: 1 of 1 decks verified" in printed


def test_build_all_writes_nothing_when_one_quarter_cannot_be_built(tmp_path, monkeypatch, capsys):
    # 2024Q4 is fine, but 2024Q3's 12-quarter chart needs 2021Q4, which the
    # fixture (2022Q1 to 2024Q4) does not have. No deck is written at all.
    data = _data_dir(tmp_path, monkeypatch)
    out = tmp_path / "out"
    code = main(["build-all", "--quarters", "2024Q4,2024Q3", "--data", str(data), "--out", str(out)])
    assert code == 2
    assert "2021Q4 has 0 of 3 months" in capsys.readouterr().err
    assert not out.exists()


def test_build_all_rejects_a_malformed_quarter_before_running_dbt(tmp_path, monkeypatch, capsys):
    import pytest

    data = _data_dir(tmp_path, monkeypatch)
    with pytest.raises(SystemExit) as exc:
        main(["build-all", "--quarters", "2024Q4,2024Q5", "--data", str(data)])
    assert exc.value.code == 2
    assert "quarter must look like 2026Q3, got '2024Q5'" in capsys.readouterr().err
    assert not (tmp_path / "build").exists()
