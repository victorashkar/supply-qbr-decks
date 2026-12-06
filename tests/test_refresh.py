"""`fetch_data.py --check`: new months, revised values, newly complete quarter.

The downloads are synthetic CSV text served by a fake opener; the expected
results below were worked out by hand from that text.
"""

import importlib.util
from datetime import date
from pathlib import Path

from supply_qbr.content import DECK_SERIES
from supply_qbr.fetch import fetch_raw, write_extract
from supply_qbr.refresh import (
    Revision,
    compare,
    last_complete_quarter,
    latest_complete_quarter,
    read_extract,
)
from supply_qbr.sources import SERIES

ROOT = Path(__file__).resolve().parents[1]
MONTHS_H1 = [f"2018-{m:02d}-01" for m in range(1, 7)]


def fred(sid, values):
    lines = [f"observation_date,{sid}"]
    lines += [f"{MONTHS_H1[i]},{v}" for i, v in enumerate(values)]
    return "\n".join(lines) + "\n"


def gscpi(values):
    # One vintage column; rows use the New York Fed's "31-Jan-18" dates.
    ends = ["31-Jan-18", "28-Feb-18", "31-Mar-18", "30-Apr-18", "31-May-18", "30-Jun-18"]
    lines = ["Date,7/1/2018"] + [f"{ends[i]},{v}" for i, v in enumerate(values)]
    return "\n".join(lines) + "\n"


# Committed state: every series has January to June 2018 except ISRATIO,
# which stops at May. So 2018Q2 is incomplete for ISRATIO and the newest
# quarter complete for all five series is 2018Q1.
OLD = {
    "ISRATIO": fred("ISRATIO", [1.40, 1.41, 1.42, 1.43, 1.44]),
    "RETAILIRSA": fred("RETAILIRSA", [1.45, 1.46, 1.44, 1.43, 1.42, 1.41]),
    "AMTMNO": fred("AMTMNO", [480000, 490000, 495000, 498000, 500000, 505000]),
    "TSIFRGHT": fred("TSIFRGHT", [130.5, 131.0, 131.2, 131.9, 132.4, 132.0]),
    "GSCPI": gscpi([0.25, 0.30, 0.10, -0.05, 0.12, 0.20]),
}

# Fresh download: ISRATIO adds June 2018 (1.45), which completes 2018Q2, and
# the Census Bureau revised May 2018 new orders from 500000 to 502500.
NEW = dict(
    OLD,
    ISRATIO=fred("ISRATIO", [1.40, 1.41, 1.42, 1.43, 1.44, 1.45]),
    AMTMNO=fred("AMTMNO", [480000, 490000, 495000, 498000, 502500, 505000]),
)


def opener_for(texts):
    urls = {s.url: sid for sid, s in SERIES.items()}
    return lambda url: texts[urls[url]].encode()


def committed_extract(tmp_path):
    folder = fetch_raw(tmp_path / "raw", date(2018, 7, 10), opener=opener_for(OLD))
    out = tmp_path / "extract"
    write_extract(folder, out, start="2018-01-01")
    return out


def load_script():
    spec = importlib.util.spec_from_file_location("fetch_data", ROOT / "scripts" / "fetch_data.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_last_complete_quarter_needs_all_three_months():
    assert last_complete_quarter({"2018-01-01", "2018-02-01", "2018-03-01"}) == "2018Q1"
    # April and May only: Q2 is not complete, so Q1 is still the newest.
    assert last_complete_quarter(set(MONTHS_H1[:5])) == "2018Q1"
    assert last_complete_quarter(set(MONTHS_H1)) == "2018Q2"
    # A gap inside a quarter (February missing) leaves no complete quarter.
    assert last_complete_quarter({"2018-01-01", "2018-03-01"}) is None


def test_latest_quarter_is_the_earliest_of_the_series():
    data = {("A", m): 1.0 for m in MONTHS_H1} | {("B", m): 1.0 for m in MONTHS_H1[:3]}
    assert latest_complete_quarter(data, ["A"]) == "2018Q2"
    assert latest_complete_quarter(data, ["A", "B"]) == "2018Q1"


def test_check_reports_new_month_revision_and_new_quarter(tmp_path, capsys):
    extract = committed_extract(tmp_path)
    before = (extract / "monthly.csv").read_bytes()
    load_script().main(
        ["--check", "--raw", str(tmp_path / "fresh"), "--out", str(extract)],
        opener=opener_for(NEW),
        today=date(2018, 8, 10),
    )
    out = capsys.readouterr().out
    assert "Committed extract: retrieved 2018-07-10, GSCPI vintage 2018-07-01" in out
    assert "Fresh download:    retrieved 2018-08-10, GSCPI vintage 2018-07-01" in out
    assert "ISRATIO: latest month 2018-05 -> 2018-06\n  new months: 2018-06\n" in out
    # 502500 - 500000 = +2,500.
    assert "AMTMNO: latest month 2018-06\n  revised values: 1\n    2018-05: 500,000 -> 502,500 (+2,500)\n" in out
    for sid in ("RETAILIRSA", "TSIFRGHT", "GSCPI"):
        assert f"{sid}: latest month 2018-06\n  no new months, no revisions\n" in out
    assert "Latest complete quarter for all series: 2018Q1 -> 2018Q2. 2018Q2 can now be reported." in out
    assert "Past values were revised" in out
    # The check never rewrites the committed extract.
    assert (extract / "monthly.csv").read_bytes() == before


def test_check_on_same_download_reports_nothing(tmp_path, capsys):
    extract = committed_extract(tmp_path)
    load_script().main(["--check", "--offline", str(tmp_path / "raw" / "2018-07-10"), "--out", str(extract)])
    out = capsys.readouterr().out
    assert out.count("no new months, no revisions") == 5
    assert "2018Q1 (unchanged); no new quarter to report yet." in out
    assert "revised" not in out


def test_compare_lists_revisions_and_dropped_months_per_series(tmp_path):
    extract = committed_extract(tmp_path)
    old = read_extract(extract / "monthly.csv")
    new = dict(old)
    new[("GSCPI", "2018-05-01")] = 0.15  # revised from 0.12: +0.03
    new[("RETAILIRSA", "2018-02-01")] = 1.47  # revised from 1.46: +0.01
    del new[("TSIFRGHT", "2018-06-01")]  # month withdrawn
    report = compare(old, new, DECK_SERIES, "2018-01-01")
    assert report.series["GSCPI"].revisions == [Revision("2018-05-01", 0.12, 0.15)]
    assert round(report.series["GSCPI"].revisions[0].change, 6) == 0.03
    assert report.series["RETAILIRSA"].revisions == [Revision("2018-02-01", 1.46, 1.47)]
    assert report.series["TSIFRGHT"].dropped_months == ["2018-06-01"]
    assert not report.series["AMTMNO"].changed
    # TSIFRGHT now stops at May, but ISRATIO already did, so the latest
    # complete quarter stays 2018Q1 and no new quarter is claimed.
    assert (report.old_quarter, report.new_quarter) == ("2018Q1", "2018Q1")
    assert not report.new_quarter_complete


def test_months_before_the_extract_start_are_ignored(tmp_path):
    old = {("GSCPI", "2018-01-01"): 0.25}
    new = {("GSCPI", "2017-12-01"): 0.40, ("GSCPI", "2018-01-01"): 0.25}
    report = compare(old, new, ["GSCPI"], "2018-01-01")
    assert not report.changed


def test_check_downloads_into_build_not_the_committed_raw_folder(tmp_path, monkeypatch, capsys):
    extract = committed_extract(tmp_path)
    monkeypatch.chdir(tmp_path)
    load_script().main(["--check", "--out", str(extract)], opener=opener_for(NEW), today=date(2018, 7, 10))
    assert "raw: build/check-raw/2018-07-10" in capsys.readouterr().out
    assert not (tmp_path / "data").exists()
