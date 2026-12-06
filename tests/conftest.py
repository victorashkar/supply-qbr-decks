from pathlib import Path

import pytest

from supply_qbr.provenance import load_provenance
from supply_qbr.warehouse import Warehouse

FIXTURES = Path(__file__).parent / "fixtures"

# A copy of data/extract/provenance.json from the 2026-12-06 fetch, frozen so
# the tests do not change when the data is fetched again.
PROV = load_provenance(FIXTURES / "provenance.json")


@pytest.fixture(scope="session")
def full_wh():
    """dbt-built warehouse over the synthetic 12-quarter fixture (see fixtures/README.md)."""
    return Warehouse.from_csv(FIXTURES / "synthetic_full.csv")
