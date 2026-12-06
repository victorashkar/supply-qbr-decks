"""Rebuilding the same quarter from the same data gives the same bytes."""

import hashlib
import io
import time
import zipfile
from datetime import datetime, timezone

import pytest
import xlsxwriter.core

import supply_qbr.render as render
from supply_qbr.content import build_content
from supply_qbr.repro import pin_core_times, sha256_file
from tests.conftest import PROV

# PROV was retrieved 2026-12-06, so every timestamp in the deck is midnight that day.
STAMP = (2026, 12, 6, 0, 0, 0)


class _LaterClock(datetime):
    """XlsxWriter reads datetime.now() for the workbook's created time."""

    @classmethod
    def now(cls, tz=None):
        return datetime(2031, 5, 17, 9, 30, 11, tzinfo=timezone.utc)


def _build_twice(full_wh, tmp_path, monkeypatch):
    deck = build_content(full_wh, "2024Q4", PROV)
    first = render.render_deck(deck, tmp_path / "first.pptx")
    # Second build on a different clock: zipfile stamps entries from time.time()
    # and XlsxWriter stamps the chart workbooks from datetime.now().
    real_time = time.time
    monkeypatch.setattr(time, "time", lambda: real_time() + 3 * 86400 + 3661)
    monkeypatch.setattr(xlsxwriter.core, "datetime", _LaterClock)
    second = render.render_deck(deck, tmp_path / "second.pptx")
    return first, second


def test_two_builds_of_the_same_quarter_have_the_same_sha256(full_wh, tmp_path, monkeypatch):
    first, second = _build_twice(full_wh, tmp_path, monkeypatch)
    assert sha256_file(first) == sha256_file(second)
    assert sha256_file(first) == hashlib.sha256(first.read_bytes()).hexdigest()


def test_without_normalizing_the_two_builds_differ(full_wh, tmp_path, monkeypatch):
    """The control: the clock really does leak into python-pptx's output."""
    monkeypatch.setattr(render, "normalize_pptx", lambda path, stamp: path)
    first, second = _build_twice(full_wh, tmp_path, monkeypatch)
    assert first.read_bytes() != second.read_bytes()


def _workbooks(z):
    names = [n for n in z.namelist() if n.startswith("ppt/embeddings/")]
    return [zipfile.ZipFile(io.BytesIO(z.read(n))) for n in names]


def test_every_entry_carries_the_retrieval_date_in_written_order(full_wh, tmp_path):
    deck = build_content(full_wh, "2024Q4", PROV)
    path = render.render_deck(deck, tmp_path / "deck.pptx")
    with zipfile.ZipFile(path) as z:
        infos = z.infolist()
        # [Content_Types].xml must stay the first entry of an OPC package.
        assert infos[0].filename == "[Content_Types].xml"
        assert {i.date_time for i in infos} == {STAMP}
        assert {i.external_attr for i in infos} == {0o100644 << 16}
        books = _workbooks(z)
        assert len(books) == 4  # demand, inventory, freight and pressure charts
        for book in books:
            assert {i.date_time for i in book.infolist()} == {STAMP}
            core = book.read("docProps/core.xml").decode()
            assert core.count("2026-12-06T00:00:00Z") == 2  # created and modified


def test_pin_core_times_replaces_only_the_two_dates():
    core = (
        b'<cp:coreProperties><dc:creator>x</dc:creator>'
        b'<dcterms:created xsi:type="dcterms:W3CDTF">2026-12-06T15:04:53Z</dcterms:created>'
        b'<dcterms:modified xsi:type="dcterms:W3CDTF">2026-12-07T01:02:03Z</dcterms:modified>'
        b"</cp:coreProperties>"
    )
    out = pin_core_times(core, datetime(2026, 12, 6))
    assert out == (
        b'<cp:coreProperties><dc:creator>x</dc:creator>'
        b'<dcterms:created xsi:type="dcterms:W3CDTF">2026-12-06T00:00:00Z</dcterms:created>'
        b'<dcterms:modified xsi:type="dcterms:W3CDTF">2026-12-06T00:00:00Z</dcterms:modified>'
        b"</cp:coreProperties>"
    )


def test_dates_before_1980_are_refused(tmp_path):
    from supply_qbr.repro import normalize_pptx

    path = tmp_path / "x.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("a.txt", "a")
    with pytest.raises(ValueError, match="1980"):
        normalize_pptx(path, datetime(1979, 12, 31))
