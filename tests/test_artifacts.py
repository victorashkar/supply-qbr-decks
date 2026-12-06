"""The committed example decks must still match the committed data extract.

artifacts/ holds one deck per quarter in cli.EXAMPLE_QUARTERS. Every deck is
verified against the extract, rebuilt and compared entry by entry, and its
headline is compared with sentences worked out by hand from
data/extract/monthly.csv (the arithmetic is in the comments below).
"""

from pathlib import Path

import pytest
from pptx import Presentation

from supply_qbr.cli import EXAMPLE_QUARTERS, main
from supply_qbr.warehouse import Warehouse

ROOT = Path(__file__).resolve().parent.parent
EXTRACT = ROOT / "data" / "extract"
DECKS = sorted((ROOT / "artifacts").glob("supply-qbr-*.pptx"))

# Summary-slide headline and watch-list headline of each committed deck,
# hand-checked against monthly.csv (quarter average = mean of its 3 months):
#
# 2021Q4, the supply chain pressure peak. GSCPI Oct-Dec 2021 = 3.923472382,
#   4.346705396, 4.426215753 -> 12.696393531 / 3 = 4.232 -> "4.23", above +1.0.
#   It is the highest quarter in the extract.
# 2023Q2, an inventory build. ISRATIO Q4 2022 (1.39, 1.41, 1.43) = 1.41,
#   Q1 2023 (1.40, 1.42, 1.44) = 1.42, Q2 2023 (1.44 x 3) = 1.44: up 0.01 and
#   then 0.02, so up two quarters at the +0.01 threshold. GSCPI averaged -1.32,
#   below -1.0.
# 2025Q3, orders down with nothing to watch. AMTMNO Q2 2025 (593,537 +
#   642,533 + 611,471) / 3 = 615,847.0; Q3 (603,586 + 611,464 + 612,874) / 3
#   = 609,308.0; -6,539 / 615,847 = -1.06% -> "down 1.1%".
# 2026Q3, the latest complete quarter. GSCPI Jul-Sep 2026 = 0.935537454,
#   1.254799423, 1.344682521 -> 3.535019398 / 3 = 1.178 -> "1.18", above +1.0.
EXPECTED = {
    "2021Q4": (
        "Q4 2021: new orders up 4.4%, inventory ratio flat at 1.29, supply chain pressure high at 4.23",
        "Watch next after Q4 2021: supply chain pressure high",
    ),
    "2023Q2": (
        "Q2 2023: new orders flat, inventory ratio up again to 1.44, supply chain pressure low at -1.32",
        "Watch next after Q2 2023: inventory ratio up two quarters",
    ),
    "2025Q3": (
        "Q3 2025: new orders down 1.1%, inventory ratio down to 1.42, supply chain pressure near normal at -0.03",
        "No rule triggered in Q3 2025: nothing on the watch list this quarter",
    ),
    "2026Q3": (
        "Q3 2026: new orders up 1.2%, inventory ratio flat at 1.35, supply chain pressure high at 1.18",
        "Watch next after Q3 2026: supply chain pressure high",
    ),
}


@pytest.fixture(scope="module")
def extract_db():
    """One dbt build of the committed extract, shared by the tests below."""
    wh = Warehouse.from_csv(EXTRACT / "monthly.csv")
    yield wh.db_path
    wh.con.close()


def _quarter(deck: Path) -> str:
    return deck.stem.removeprefix("supply-qbr-")


def _titles(deck: Path) -> list[str]:
    return [s.shapes.title.text for s in Presentation(deck).slides]


def _sections(deck: Path) -> list[str]:
    """Slide section labels without the quarter: 'DEMAND | Q4 2021' -> 'DEMAND'."""
    out = []
    for slide in Presentation(deck).slides:
        labels = [sh.text_frame.text for sh in slide.shapes
                  if sh.has_text_frame and " | Q" in sh.text_frame.text]
        assert len(labels) == 1, labels
        out.append(labels[0].split(" | ")[0])
    return out


def test_one_committed_deck_per_example_quarter(extract_db):
    latest = Warehouse(extract_db).latest_complete_quarter(
        ["AMTMNO", "ISRATIO", "RETAILIRSA", "TSIFRGHT", "GSCPI"])
    assert latest == "2026Q3"
    expected = [latest if q == "latest" else q for q in EXAMPLE_QUARTERS]
    assert sorted(_quarter(d) for d in DECKS) == sorted(expected) == sorted(EXPECTED)


@pytest.mark.parametrize("deck", DECKS, ids=lambda p: p.name)
def test_committed_deck_verifies(deck, extract_db, capsys):
    assert main(["verify", str(deck), "--data", str(EXTRACT), "--db", str(extract_db)]) == 0
    assert "of" in capsys.readouterr().out


@pytest.mark.parametrize("deck", DECKS, ids=lambda p: p.name)
def test_committed_deck_headlines_match_the_hand_checked_story(deck):
    titles = _titles(deck)
    summary, watch = EXPECTED[_quarter(deck)]
    assert titles[0] == summary
    assert titles[5] == watch


def test_each_quarter_tells_a_different_story():
    summaries = [_titles(d)[0] for d in DECKS]
    watch = [_titles(d)[5] for d in DECKS]
    assert len(set(summaries)) == len(DECKS)
    # Pressure reads high at the 2021 peak and in 2026Q3, low in 2023Q2 and
    # near normal in 2025Q3: three different bands across four decks.
    bands = {_quarter(d): s.split("supply chain pressure ")[1].split(" at ")[0]
             for d, s in zip(DECKS, summaries)}
    assert bands == {"2021Q4": "high", "2023Q2": "low", "2025Q3": "near normal", "2026Q3": "high"}
    # Only the 2023 inventory build trips the inventory rule; only 2025Q3 is empty.
    assert [w for w in watch if "inventory ratio up two quarters" in w] == [watch[1]]
    assert [w for w in watch if w.startswith("No rule triggered")] == [watch[2]]


def test_the_format_stays_fixed_across_quarters():
    layouts = [[s.slide_layout.name for s in Presentation(d).slides] for d in DECKS]
    assert all(lay == layouts[0] for lay in layouts) and len(layouts[0]) == 7
    sections = [_sections(d) for d in DECKS]
    assert all(s == sections[0] for s in sections)
    assert sections[0] == ["EXECUTIVE SUMMARY", "DEMAND", "INVENTORY", "FREIGHT",
                           "SUPPLY CHAIN PRESSURE", "RISKS AND WATCH LIST", "METHOD AND SOURCES"]


def test_committed_provenance_describes_the_committed_extract():
    """rows and extract_sha256 in provenance.json match monthly.csv byte for byte."""
    import hashlib

    from supply_qbr.provenance import load_provenance

    prov = load_provenance(EXTRACT / "provenance.json")
    data = (EXTRACT / "monthly.csv").read_bytes()
    assert hashlib.sha256(data).hexdigest() == prov.extract_sha256
    assert len(data.decode().splitlines()) - 1 == prov.rows  # minus the header line


def _entries(path):
    """Every zip entry's name, time and uncompressed bytes, in order."""
    import zipfile

    with zipfile.ZipFile(path) as z:
        return [(i.filename, i.date_time, z.read(i)) for i in z.infolist()]


def test_build_all_reproduces_every_committed_deck(tmp_path, extract_db, capsys):
    """Same quarters, same extract: same entries, same times, same contents.

    Entries are compared uncompressed because a different zlib build (for
    example on the CI runner) may compress the same bytes differently; on one
    machine the whole file's SHA-256 matches (tests/test_repro.py).
    """
    out = tmp_path / "decks"
    assert main(["build-all", "--out", str(out), "--data", str(EXTRACT), "--db", str(extract_db)]) == 0
    assert f"build-all: {len(DECKS)} of {len(DECKS)} decks verified" in capsys.readouterr().out
    assert sorted(p.name for p in out.iterdir()) == [d.name for d in DECKS]
    for committed in DECKS:
        assert _entries(out / committed.name) == _entries(committed), committed.name
