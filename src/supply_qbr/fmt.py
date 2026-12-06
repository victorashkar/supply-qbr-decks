"""Number formats used on slides.

Every number that appears on a slide goes through one of these functions, so
the verifier knows exactly how each one was rounded. Rounding is half-even
(Python's round) applied once to the unrounded value from DuckDB.
"""

from __future__ import annotations


def _clean(x: float, places: int) -> float:
    r = round(x, places)
    return r + 0.0 if r != 0 else 0.0  # turn -0.0 into 0.0


def ratio(x: float) -> str:
    """Inventories-to-sales ratio in months of sales: 1.35"""
    return f"{_clean(x, 2):.2f}"


def index(x: float) -> str:
    """Index level to one place: 135.3 (freight index)"""
    return f"{_clean(x, 1):.1f}"


def sd(x: float) -> str:
    """GSCPI level in standard deviations: 1.18"""
    return f"{_clean(x, 2):.2f}"


def signed(x: float, places: int) -> str:
    v = _clean(x, places)
    sign = "+" if v > 0 else ""
    return f"{sign}{v:.{places}f}"


def pct(x: float) -> str:
    """Signed percent change: +1.2%"""
    return signed(x, 1) + "%"


def usd_bn(millions: float) -> str:
    """Dollar level given in millions, shown in billions: $668.8bn"""
    return f"${_clean(millions / 1000, 1):.1f}bn"


def pct_abs(x: float) -> str:
    """Size of a percent change for use after 'rose' or 'fell': 1.2%"""
    return f"{abs(_clean(x, 1)):.1f}%"
