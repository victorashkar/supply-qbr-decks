"""The committed example decks must still match the committed data extract."""

from pathlib import Path

import pytest

from supply_qbr.cli import main

ROOT = Path(__file__).resolve().parent.parent
DECKS = sorted((ROOT / "artifacts").glob("supply-qbr-*.pptx"))


def test_at_least_one_committed_deck():
    assert DECKS


@pytest.mark.parametrize("deck", DECKS, ids=lambda p: p.name)
def test_committed_deck_verifies(deck, capsys):
    assert main(["verify", str(deck), "--data", str(ROOT / "data" / "extract")]) == 0


def test_committed_provenance_describes_the_committed_extract():
    """rows and extract_sha256 in provenance.json match monthly.csv byte for byte."""
    import hashlib

    from supply_qbr.provenance import load_provenance

    extract = ROOT / "data" / "extract"
    prov = load_provenance(extract / "provenance.json")
    data = (extract / "monthly.csv").read_bytes()
    assert hashlib.sha256(data).hexdigest() == prov.extract_sha256
    assert len(data.decode().splitlines()) - 1 == prov.rows  # minus the header line


def _entries(path):
    """Every zip entry's name, time and uncompressed bytes, in order."""
    import zipfile

    with zipfile.ZipFile(path) as z:
        return [(i.filename, i.date_time, z.read(i)) for i in z.infolist()]


def test_rebuilding_the_committed_deck_reproduces_it(tmp_path, capsys):
    """Same quarter, same extract: same entries, same times, same contents.

    Entries are compared uncompressed because a different zlib build (for
    example on the CI runner) may compress the same bytes differently; on one
    machine the whole file's SHA-256 matches (tests/test_repro.py).
    """
    committed = ROOT / "artifacts" / "supply-qbr-2026Q3.pptx"
    out = tmp_path / "decks"
    assert main(["build", "--quarter", "2026Q3", "--out", str(out),
                 "--data", str(ROOT / "data" / "extract")]) == 0
    assert _entries(out / committed.name) == _entries(committed)
