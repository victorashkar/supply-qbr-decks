# Data

All figures in this repository come from five public US and international
supply-chain indicators. None of it is company data, and nothing here describes
any employer's business or results.

| Series | What it measures | Publisher | Source URL | Licence / terms |
|---|---|---|---|---|
| ISRATIO | Total business inventories to sales ratio (months of sales) | US Census Bureau, republished by FRED (St. Louis Fed) | https://fred.stlouisfed.org/graph/fredgraph.csv?id=ISRATIO | US government data, public domain; cite the Census Bureau and FRED |
| RETAILIRSA | Retailers inventories to sales ratio (months of sales) | US Census Bureau via FRED | https://fred.stlouisfed.org/graph/fredgraph.csv?id=RETAILIRSA | Public domain; cite the Census Bureau and FRED |
| AMTMNO | Manufacturers' new orders, total manufacturing (millions of dollars, seasonally adjusted) | US Census Bureau via FRED | https://fred.stlouisfed.org/graph/fredgraph.csv?id=AMTMNO | Public domain; cite the Census Bureau and FRED |
| TSIFRGHT | Transportation Services Index, freight (index, 2000 = 100) | US Bureau of Transportation Statistics via FRED | https://fred.stlouisfed.org/graph/fredgraph.csv?id=TSIFRGHT | Public domain; cite BTS and FRED |
| GSCPI | Global Supply Chain Pressure Index (standard deviations from average) | Federal Reserve Bank of New York | https://www.newyorkfed.org/medialibrary/research/interactives/data/gscpi/gscpi_interactive_data.csv | Free to use with attribution under the New York Fed terms of use |

Retrieval date of the committed extract: **2026-12-06** (also recorded in
`data/extract/provenance.json`).

## How it is fetched

```
python scripts/fetch_data.py
```

1. Each URL is downloaded unchanged into `data/raw/<retrieval date>/` and a
   `manifest.json` records the URL, byte count and SHA-256 checksum of every
   file. The raw folder is not committed (it is about 260 KB, mostly the GSCPI
   file with every past release).
2. The files are checked against the manifest, parsed and trimmed to months
   from 2018-01 onward. The result is written to `data/extract/monthly.csv`
   (one row per series and month) with `data/extract/provenance.json`. Both
   are committed, so tests and deck builds run offline.
   A file that looks damaged stops the run with an error naming the series
   and line: an empty file, a line cut off before its value, a value that
   is not a finite number, or two values for the same month. Blank lines
   and the publishers' missing markers (`.`, `#N/A`) are skipped.

To rebuild the extract from a raw folder you already have:
`python scripts/fetch_data.py --offline data/raw/2026-12-06`.

## Checking for new data before rebuilding

```
python scripts/fetch_data.py --check
```

downloads the five files into `build/check-raw/<today>/` (never into
`data/raw/`, so the raw folder the committed extract came from is not
overwritten) and compares them with `data/extract/monthly.csv` from 2018-01
onward. It does not change the extract. For each series it prints:

- the latest month before and after;
- **new months**: months in the download that the extract does not have;
- **revised values**: months in both whose value changed, as old -> new and
  the change;
- months the extract has that the download no longer has, if any.

Then it says which quarter is the latest one complete (all three months) for
all five series, before and after. If that moved, for example from 2026Q3 to
2026Q4, the line reads `2026Q4 can now be reported`: `supply-qbr build`
with `latest` would build that quarter after the extract is refreshed. If
any past value changed it adds a note that a deck rebuilt from the download
can show different figures for quarters already reported, which is why the
committed decks are tied to one retrieval date (see Revisions below).

The comparison is exact (values are stored with full precision, so an
unchanged value reads back identical). For the GSCPI the download is
compared through its newest vintage column, the same one the extract keeps,
so a new New York Fed release that revises earlier months shows up as
revised values.

To compare a raw folder you already have: `python scripts/fetch_data.py
--check --offline build/check-raw/2026-12-06`. To accept the new data, run
`python scripts/fetch_data.py` as above.

Run on 2026-12-06, the day of the committed extract, the check found no new
months and no revisions in any series; the latest complete quarter stayed
2026Q3. The tests (`tests/test_refresh.py`) serve two hand-made downloads
through a fake opener: one where ISRATIO gains June 2018, which completes
2018Q2 for every series (2018Q1 -> 2018Q2), and where May 2018 new orders
are revised from 500,000 to 502,500 (+2,500), and check that exact report.
The lines for those two series read (synthetic numbers):

```
ISRATIO: latest month 2018-05 -> 2018-06
  new months: 2018-06
AMTMNO: latest month 2018-06
  revised values: 1
    2018-05: 500,000 -> 502,500 (+2,500)
...
Latest complete quarter for all series: 2018Q1 -> 2018Q2. 2018Q2 can now be reported.
```

## Notes on each source

- **GSCPI vintages.** The New York Fed CSV has one column per monthly release,
  because each release revises earlier months. The parser keeps only the
  newest release column (recorded as `gscpi_vintage` in the provenance file,
  2026-12-01 for the committed extract) so a deck never mixes two estimates.
- **GSCPI file format.** The design first named the GSCPI Excel workbook. That
  link now redirects to a 404 page, and the working workbook link serves a
  legacy binary .xls file. The CSV above is what the New York Fed's own
  interactive chart loads, and holds the same index.
- **Release timing.** On the retrieval date the latest month was 2026-09 for
  ISRATIO, RETAILIRSA and TSIFRGHT, 2026-10 for AMTMNO and 2026-11 for GSCPI.
  A quarter is only reported once all three of its months exist for a series.
- **Revisions.** FRED series are revised after release. A deck built from a
  later download may show slightly different past values; the provenance
  file pins which download a deck used, and the deck's last slide (method
  and sources) prints that retrieval date and the GSCPI vintage. The
  verifier compares that slide with `provenance.json`, so a deck checked
  against a newer download fails until it is rebuilt.

## Synthetic fixtures

Small CSV files under `tests/fixtures/` are hand-written synthetic numbers used
only to check calculations by hand. They are labelled as synthetic in the
files themselves and are never used in the committed decks.
