from pathlib import Path

import pytest

from supply_qbr.warehouse import Warehouse

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def full_wh():
    """Warehouse over the synthetic 12-quarter fixture (see fixtures/README.md)."""
    return Warehouse(FIXTURES / "synthetic_full.csv")
