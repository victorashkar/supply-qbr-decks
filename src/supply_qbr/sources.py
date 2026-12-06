"""The five public series the decks are built from.

Each entry says where the numbers come from, what unit they are in and how
they should be summarised for a quarter. Nothing here is company data.
"""

from __future__ import annotations

from dataclasses import dataclass

FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"
GSCPI_CSV = (
    "https://www.newyorkfed.org/medialibrary/research/interactives/data/gscpi/"
    "gscpi_interactive_data.csv"
)


@dataclass(frozen=True)
class Series:
    series_id: str
    name: str
    unit: str
    publisher: str
    url: str
    licence: str
    # "ratio" and "index" values are compared in points; "level" in percent.
    kind: str


FRED_LICENCE = "US government data, public domain; cite the publisher and FRED"

SERIES: dict[str, Series] = {
    s.series_id: s
    for s in (
        Series(
            "ISRATIO",
            "Total business inventories to sales ratio",
            "months of sales",
            "US Census Bureau via FRED",
            FRED_CSV.format(series_id="ISRATIO"),
            FRED_LICENCE,
            "ratio",
        ),
        Series(
            "RETAILIRSA",
            "Retailers inventories to sales ratio",
            "months of sales",
            "US Census Bureau via FRED",
            FRED_CSV.format(series_id="RETAILIRSA"),
            FRED_LICENCE,
            "ratio",
        ),
        Series(
            "AMTMNO",
            "Manufacturers' new orders, total manufacturing",
            "millions of US dollars, seasonally adjusted",
            "US Census Bureau via FRED",
            FRED_CSV.format(series_id="AMTMNO"),
            FRED_LICENCE,
            "level",
        ),
        Series(
            "TSIFRGHT",
            "Transportation Services Index, freight",
            "index, 2000 = 100",
            "US Bureau of Transportation Statistics via FRED",
            FRED_CSV.format(series_id="TSIFRGHT"),
            FRED_LICENCE,
            "index",
        ),
        Series(
            "GSCPI",
            "Global Supply Chain Pressure Index",
            "standard deviations from the long-run average",
            "Federal Reserve Bank of New York",
            GSCPI_CSV,
            "Free to use with attribution under the New York Fed terms of use",
            "index",
        ),
    )
}
