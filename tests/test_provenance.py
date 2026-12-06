import copy
import json

import pytest

from supply_qbr.cli import main
from supply_qbr.provenance import Provenance, ProvenanceError
from tests.conftest import FIXTURES

RAW = json.loads((FIXTURES / "provenance.json").read_text())


def test_fixture_reads_back_as_written():
    p = Provenance.from_dict(RAW)
    assert (p.retrieved, p.gscpi_vintage, p.extract_start, p.rows) == (
        "2026-12-06", "2026-12-01", "2018-01-01", 528)
    assert sorted(p.raw_files) == ["AMTMNO", "GSCPI", "ISRATIO", "RETAILIRSA", "TSIFRGHT"]
    assert p.raw_files["GSCPI"].bytes == 237624
    assert p.raw_files["ISRATIO"].sha256.startswith("1dc787d1")


@pytest.mark.parametrize(
    "edit, message",
    [
        (lambda d: d.pop("gscpi_vintage"), "missing gscpi_vintage"),
        (lambda d: d.update(retrieved="6 Dec 2026"), "not a YYYY-MM-DD date"),
        (lambda d: d.update(rows=0), "not a positive count"),
        (lambda d: d["raw_files"]["TSIFRGHT"].pop("url"), "TSIFRGHT has no url"),
        (lambda d: d["raw_files"]["AMTMNO"].update(sha256="abc"), "AMTMNO has a malformed"),
    ],
)
def test_incomplete_or_malformed_provenance_is_refused(edit, message):
    d = copy.deepcopy(RAW)
    edit(d)
    with pytest.raises(ProvenanceError, match=message):
        Provenance.from_dict(d)


def test_deck_series_without_a_raw_file_is_refused():
    d = copy.deepcopy(RAW)
    del d["raw_files"]["GSCPI"]
    with pytest.raises(ProvenanceError, match="no raw file for GSCPI"):
        Provenance.from_dict(d).require(["ISRATIO", "GSCPI"])


def test_cli_reports_bad_provenance_instead_of_crashing(tmp_path, capsys):
    import shutil

    d = tmp_path / "data"
    d.mkdir()
    shutil.copy(FIXTURES / "synthetic_full.csv", d / "monthly.csv")
    (d / "provenance.json").write_text(json.dumps({"retrieved": "2026-12-06"}))
    assert main(["build", "--data", str(d), "--out", str(tmp_path / "out")]) == 2
    assert "provenance is missing" in capsys.readouterr().err
