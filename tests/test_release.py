"""docs/releases/v1.0.0.md must describe the code and decks it was released with.

The version is the package's, and each row of the deck table is redone here:
the SHA-256 of the committed file and the verifier's counts on it.
"""

import hashlib
import re
from pathlib import Path

import pytest

import supply_qbr
from supply_qbr.cli import main

ROOT = Path(__file__).resolve().parent.parent
NOTES = ROOT / "docs" / "releases" / f"v{supply_qbr.__version__}.md"
TEXT = NOTES.read_text(encoding="utf-8")
ROW = re.compile(r"^\| (Q\d \d{4}) \| (\d+) \| (\d+) \| (\d+) \| (\d+) of (\d+) \| ([0-9a-f]{64}) \|$", re.M)


def _rows() -> dict[str, tuple]:
    return {m.group(1): m.groups()[1:] for m in ROW.finditer(TEXT)}


def _quarter(label: str) -> str:
    q, year = label.split()      # "Q4 2021" -> "2021Q4"
    return f"{year}{q}"


def test_notes_exist_for_the_package_version():
    assert supply_qbr.__version__ == "1.0.0"
    assert TEXT.startswith(f"# supply-qbr-decks {supply_qbr.__version__}\n")
    assert f"Tag: `v{supply_qbr.__version__}`" in TEXT


def test_one_row_per_committed_deck():
    decks = sorted(p.stem.removeprefix("supply-qbr-") for p in (ROOT / "artifacts").glob("*.pptx"))
    assert sorted(_quarter(k) for k in _rows()) == decks


def test_sha256_matches_the_committed_file():
    for label, row in _rows().items():
        data = (ROOT / "artifacts" / f"supply-qbr-{_quarter(label)}.pptx").read_bytes()
        assert hashlib.sha256(data).hexdigest() == row[5], label


def test_total_is_the_sum_of_the_rows():
    rows = _rows().values()
    # 167 + 170 + 167 + 167 = 671
    total = sum(int(r[3]) for r in rows)
    assert total == 671 == sum(int(r[4]) for r in rows)
    for text, table, chart, matched, _, _ in rows:
        assert int(text) + int(table) + int(chart) == int(matched)
    assert "671 of 671 figures match (100.0 percent)" in TEXT


@pytest.fixture(scope="module")
def reports(tmp_path_factory):
    """Verify each committed deck once against a dbt build of the extract."""
    import json
    from supply_qbr.warehouse import Warehouse

    wh = Warehouse.from_csv(ROOT / "data" / "extract" / "monthly.csv")
    out = tmp_path_factory.mktemp("verify")
    found = {}
    for label in _rows():
        q = _quarter(label)
        path = out / f"{q}.json"
        assert main(["verify", str(ROOT / "artifacts" / f"supply-qbr-{q}.pptx"),
                     "--db", str(wh.db_path), "--json", str(path)]) == 0
        found[label] = json.loads(path.read_text())
    wh.con.close()
    return found


def test_counts_match_the_verifier(reports):
    for label, (text, table, chart, matched, checked, _) in _rows().items():
        r = reports[label]
        assert (r["text_figures"], r["table_cells"], r["chart_points"]) == (int(text), int(table), int(chart))
        assert (r["figures_matched"], r["figures_checked"]) == (int(matched), int(checked))
        assert r["percent_matched"] == 100.0
