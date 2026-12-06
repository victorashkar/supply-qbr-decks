import pytest

from supply_qbr.parse import parse_fred_csv, parse_gscpi_csv


def test_fred_rows_are_month_starts_and_skip_missing():
    text = "observation_date,ISRATIO\n2024-01-01,1.37\n2024-02-01,.\n2024-03-01,1.38\n"
    assert parse_fred_csv(text, "ISRATIO") == [
        ("ISRATIO", "2024-01-01", 1.37),
        ("ISRATIO", "2024-03-01", 1.38),
    ]


def test_fred_header_must_name_the_series():
    with pytest.raises(ValueError):
        parse_fred_csv("observation_date,AMTMNO\n2024-01-01,5\n", "ISRATIO")


def test_gscpi_uses_newest_vintage_column_only():
    # Two vintages; the older one has a different (pre-revision) estimate.
    text = (
        "Date,8/1/2026,9/1/2026\n"
        "31-Jul-26,0.90,0.94\n"
        "31-Aug-26,#N/A,1.25\n"
    )
    vintage, rows = parse_gscpi_csv(text)
    assert vintage == "2026-09-01"
    assert rows == [("GSCPI", "2026-07-01", 0.94), ("GSCPI", "2026-08-01", 1.25)]


def test_gscpi_vintage_order_does_not_matter():
    text = "Date,9/1/2026,8/1/2026\n31-Jul-26,0.94,0.90\n"
    vintage, rows = parse_gscpi_csv(text)
    assert vintage == "2026-09-01"
    assert rows == [("GSCPI", "2026-07-01", 0.94)]


def test_gscpi_two_digit_years_before_2000():
    text = "Date,9/1/2026\n30-Sep-97,-0.49\n"
    _, rows = parse_gscpi_csv(text)
    assert rows == [("GSCPI", "1997-09-01", -0.49)]
