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
