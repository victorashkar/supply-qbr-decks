# Changelog

All notable changes to this project are listed here. Version headings start
at the first release.

## [Unreleased]

### Changed
- The README architecture diagram now shows the three dbt models and their
  tests, the seven slide builders, the verify JSON report and the Docker
  image, and the module table lists every file in `src/` (18), the dbt
  models and the scripts; `tests/test_docs.py` fails if a module or slide
  builder is missing. `docs/HOW_IT_WORKS.md` gains a step-by-step walk
  through the same path.
- When the names of the triggered watch rules do not fit the headline box,
  the watch-list headline gives the count ("4 of 4 watch rules triggered")
  instead. Only all four do not fit: 143 characters, three lines in a
  two-line box; any three are 110 to 116 characters and are still named.
- Each series' 12-quarter chart history is read with one range query
  instead of one query per quarter (60 queries to 5 for slide content, 109
  to 10 for verification). A missing or incomplete quarter anywhere in the
  range is still refused and named. On the committed extract the median
  content time went from 12.3 ms to 2.6 ms and verify from 35.6 ms to
  18.1 ms; the deck bytes are unchanged.

### Added
- `benchmarks/bench.py` reports figures checked per slide, chart points
  split into data (60) and threshold (24), and with `--checkout-runs N` the
  time from `git clone` to a verified deck (median 2.79 s over 5 runs on the
  laptop in the README, libraries already installed). The README Results
  table and `benchmarks/results.json` are re-measured on the seven-slide
  Q3 2026 deck.
- `python scripts/render_slides.py` draws the latest committed deck with
  headless LibreOffice: `docs/slide-summary.png` and
  `docs/slide-inventory.png` (1600 x 900) and `docs/slides.gif` (all seven
  slides), now shown in the README. `docker/render.Dockerfile` provides
  LibreOffice, poppler and the Carlito font; CI has a `render` job.
- A `Dockerfile`: `docker build -t supply-qbr .` then
  `docker run --rm -v "$PWD/out:/out" supply-qbr` runs `dbt build` (26 of
  26 tests), writes the latest deck to `out/` and verifies it (167 of 167
  figures). Library versions are pinned in `docker/constraints.txt`; the
  container's decks are byte-identical to the four in `artifacts/`. CI has a
  `docker` job that builds and runs the image.
- `python scripts/fetch_data.py --check` downloads the five series into
  `build/check-raw/` and compares them with the committed extract: new
  months and revised values (old -> new and the change) per series, and
  whether a new quarter is now complete for all five so it can be reported.
  The extract is not changed. On 2026-12-06 it found no new months or
  revisions; the latest complete quarter stays 2026Q3.
- `supply-qbr verify` checks the layout of every slide: each shape and the
  master's data label lie on the slide, no two overlap (tables taken at the
  height their wrapped cells grow to), and each text box's text fits it,
  estimated from font size and box size (the headline box holds 134
  characters at 26 pt). The four committed decks pass; a deck with a
  228-character headline fails.
- `supply-qbr verify DECK --json report.json` writes a per-slide report:
  text figures, table cells and chart points checked, how many matched, the
  percent matched and the errors, with deck totals (schema in
  docs/verify-report.schema.json). The console output now splits each
  slide's count the same way. CI writes a report for every committed deck
  and uploads them as an artifact; each deck checks 100.0 percent (167, 170,
  167 and 167 figures).
- `supply-qbr build-all --quarters 2021Q4,2023Q2,2025Q3,latest` builds and
  verifies several quarters' decks from one dbt build; the content of every
  deck is computed before any file is written. Example decks for Q4 2021
  (supply chain pressure peak), Q2 2023 (inventory build) and Q3 2025 are
  committed next to Q3 2026, and tests check each one's headline against
  hand-worked figures and that all four keep the same seven-slide format.
- Rebuilding the same quarter from the same data now writes a byte-identical
  .pptx: zip entries are stamped with the data retrieval date in a fixed
  order, and each chart's embedded workbook has its created and modified
  dates pinned to that date. A test compares the SHA-256 of two builds, and
  `benchmarks/bench.py` reports whether all its builds were identical.
- The quarterly rollup is now a dbt-duckdb project (dbt/): a staging model
  over monthly.csv and quarterly and quarter coverage models, with 26 dbt
  tests (not null, unique series and month, unique series and quarter,
  known series, a plausible range for each series, and a custom test that
  every reported quarter has three months). `supply-qbr build` and
  `verify` run `dbt build` first and print how many dbt tests passed, or
  read an already built file with `--db`; `supply-qbr dbt-report` prints
  the counts from dbt's run_results.json. CI runs `dbt build`.
- Method and sources slide: a full-width native table of each series' code,
  publisher, unit, licence, retrieval date and vintage (the GSCPI release
  read, or "Latest at retrieval" for FRED), the calculation steps below it,
  and download URLs and checksums in the notes. The verifier rebuilds each
  row from sources.py and provenance.json. The deck now has all seven
  slides; the Q3 2026 deck checks 167 of 167 figures.
- An incomplete or malformed provenance.json is refused with a clear error
  instead of a traceback.
- Risks and watch list slide: four written rules (stock building while
  orders fall, inventory ratio up two quarters, freight down two quarters,
  GSCPI above +1.0) list each triggered item with the readings and
  thresholds that tripped it in a table, or "No rule triggered". The
  verifier re-reads each reading from DuckDB and re-tests its threshold. The
  deck now has six slides.
- Pressure slide: a native line chart of the New York Fed GSCPI for 12
  quarters with the reported quarter in the accent colour and the +1.0 and
  -1.0 thresholds drawn as dashed constant chart series, a prior/current
  quarter table with QoQ and YoY change in points, a count of quarters
  outside the band, and notes explaining standard deviations. The verifier
  checks every threshold point against the thresholds in findings.py. The
  deck now has five slides.
- Freight slide: a native line chart of the freight Transportation Services
  Index (TSIFRGHT) for 12 quarters with the reported quarter marked in the
  accent colour, a prior/current quarter table with QoQ and YoY percent, the
  freight finding (1 percent threshold) as headline and speaker notes. The
  deck now has four slides.
- Demand slide: a native clustered column chart of manufacturers' new orders
  (AMTMNO) for 12 quarters in $bn with the reported quarter in the accent
  colour, a prior/current quarter table with QoQ and YoY percent, the orders
  finding as headline and speaker notes. The deck now has three slides.
- The verifier checks each chart's type and which point is in the accent
  colour, and compares column values read from the chart XML with DuckDB.
