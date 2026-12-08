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


# Malformed downloads. An interrupted or rate-limited download can leave an
# empty file or a last line cut off before the comma. These used to surface
# as a bare StopIteration or IndexError that named neither the series nor the
# line; each must now be a ValueError that says which.

def test_fred_empty_file_is_a_clear_error():
    with pytest.raises(ValueError, match="ISRATIO.*empty"):
        parse_fred_csv("", "ISRATIO")


def test_fred_row_cut_off_before_the_value_names_the_line():
    text = "observation_date,ISRATIO\n2024-01-01,1.37\n2024-02-01\n"
    with pytest.raises(ValueError, match="ISRATIO line 3"):
        parse_fred_csv(text, "ISRATIO")


def test_fred_row_with_extra_field_names_the_line():
    text = "observation_date,ISRATIO\n2024-01-01,1.37,9\n"
    with pytest.raises(ValueError, match="ISRATIO line 2"):
        parse_fred_csv(text, "ISRATIO")


def test_fred_blank_lines_are_still_skipped():
    text = "observation_date,ISRATIO\n2024-01-01,1.37\n\n2024-02-01,1.38\n\n"
    assert [r[2] for r in parse_fred_csv(text, "ISRATIO")] == [1.37, 1.38]


def test_fred_header_only_gives_no_rows():
    # A valid file with no observations yet is not malformed.
    assert parse_fred_csv("observation_date,ISRATIO\n", "ISRATIO") == []


def test_fred_bad_date_or_number_names_the_line():
    with pytest.raises(ValueError, match="ISRATIO line 2"):
        parse_fred_csv("observation_date,ISRATIO\n2024-13-01,1.37\n", "ISRATIO")
    with pytest.raises(ValueError, match="ISRATIO line 2"):
        parse_fred_csv("observation_date,ISRATIO\n2024-01-01,1,37\n", "ISRATIO")
    with pytest.raises(ValueError, match="ISRATIO line 2"):
        parse_fred_csv("observation_date,ISRATIO\n2024-01-01,abc\n", "ISRATIO")


@pytest.mark.parametrize("raw", ["nan", "NaN", "inf", "-inf", "Infinity"])
def test_fred_non_finite_value_is_rejected(raw):
    # float() accepts these words; a quarter average over them would be NaN
    # or infinite, so they must stop the parse rather than reach DuckDB.
    with pytest.raises(ValueError, match="ISRATIO line 2"):
        parse_fred_csv(f"observation_date,ISRATIO\n2024-01-01,{raw}\n", "ISRATIO")


def test_fred_two_values_for_one_month_is_rejected():
    # Two rows in January would count as two of a quarter's three months in
    # a plain row count, and in the refresh check the second silently wins.
    text = "observation_date,ISRATIO\n2024-01-01,1.37\n2024-01-15,1.40\n"
    with pytest.raises(ValueError, match="ISRATIO line 3.*2024-01-01"):
        parse_fred_csv(text, "ISRATIO")


def test_gscpi_empty_file_is_a_clear_error():
    with pytest.raises(ValueError, match="GSCPI.*empty"):
        parse_gscpi_csv("")


def test_gscpi_non_finite_value_is_rejected():
    with pytest.raises(ValueError, match="GSCPI line 2"):
        parse_gscpi_csv("Date,9/1/2026\n30-Sep-97,NaN\n")


def test_gscpi_two_rows_for_one_month_is_rejected():
    text = "Date,9/1/2026\n30-Sep-97,1.0\n31-Oct-97,1.1\n30-Sep-97,2.0\n"
    with pytest.raises(ValueError, match="GSCPI line 4.*1997-09-01"):
        parse_gscpi_csv(text)


def test_gscpi_trailing_empty_header_column_is_ignored():
    # A file saved from a spreadsheet can end each line with a comma.
    text = "Date,8/1/2026,9/1/2026,\n31-Aug-26,1.20,1.25,\n"
    vintage, rows = parse_gscpi_csv(text)
    assert vintage == "2026-09-01"
    assert rows == [("GSCPI", "2026-08-01", 1.25)]


def test_gscpi_bad_row_date_names_the_line():
    with pytest.raises(ValueError, match="GSCPI line 2"):
        parse_gscpi_csv("Date,9/1/2026\nSept 97,1.0\n")
