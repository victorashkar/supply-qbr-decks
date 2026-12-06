import csv
import json

import pytest

from supply_qbr.fetch import fetch_raw, verify_raw, write_extract
from supply_qbr.sources import SERIES

FAKE = {
    "ISRATIO": "observation_date,ISRATIO\n2017-12-01,1.40\n2018-01-01,1.41\n",
    "RETAILIRSA": "observation_date,RETAILIRSA\n2018-01-01,1.45\n",
    "AMTMNO": "observation_date,AMTMNO\n2018-01-01,500000\n",
    "TSIFRGHT": "observation_date,TSIFRGHT\n2018-01-01,130.5\n",
    "GSCPI": "Date,1/1/2018\n31-Jan-18,0.25\n",
}


def fake_opener(url):
    for sid, s in SERIES.items():
        if s.url == url:
            return FAKE[sid].encode()
    raise AssertionError(url)


def test_fetch_writes_manifest_with_checksums(tmp_path):
    from datetime import date

    folder = fetch_raw(tmp_path, date(2026, 12, 6), opener=fake_opener)
    manifest = verify_raw(folder)
    assert folder.name == "2026-12-06"
    assert set(manifest["files"]) == set(SERIES)
    # sha256 of b"Date,1/1/2018\n31-Jan-18,0.25\n" computed independently.
    import hashlib

    assert manifest["files"]["GSCPI"]["sha256"] == hashlib.sha256(FAKE["GSCPI"].encode()).hexdigest()


def test_tampered_raw_file_is_rejected(tmp_path):
    from datetime import date

    folder = fetch_raw(tmp_path, date(2026, 12, 6), opener=fake_opener)
    (folder / "ISRATIO.csv").write_text("observation_date,ISRATIO\n2018-01-01,9.99\n")
    with pytest.raises(ValueError, match="checksum"):
        verify_raw(folder)


def test_extract_trims_to_start_and_records_vintage(tmp_path):
    from datetime import date

    folder = fetch_raw(tmp_path / "raw", date(2026, 12, 6), opener=fake_opener)
    path = write_extract(folder, tmp_path / "out", start="2018-01-01")
    with path.open() as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 5  # the 2017-12 ISRATIO row is dropped
    assert {r["series_id"] for r in rows} == set(SERIES)
    prov = json.loads((tmp_path / "out" / "provenance.json").read_text())
    assert prov["gscpi_vintage"] == "2018-01-01"
    assert prov["rows"] == 5
