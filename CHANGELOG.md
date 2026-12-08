# Changelog

All notable changes to this project are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and version numbers
follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Each pull request adds its line under Unreleased, newest first, ending with
the pull request number. At a release those lines move under a new version
heading, which must match the version in `pyproject.toml`.

## [Unreleased]

### Added
- `docs/WORKED_EXAMPLE.md`: the inventory slide of the Q3 2026 deck
  checked by hand. All 35 of its figures are worked out from the rows of
  `monthly.csv` (averages, changes in points, rounding once, the 0.01 rule
  behind the headline, the 24 chart points), with the +1.2% new orders
  change and the verify output for a hand-edited cell. Linked from the
  README and `docs/HOW_IT_WORKS.md`; `tests/test_worked_example.py` checks
  every number in it against the data and the deck, and the suite is now
  310 tests. ([#55])
- `supply-qbr compare`: the four example quarters side by side (new
  orders, both inventories-to-sales ratios, freight and GSCPI with their
  QoQ and YoY changes, the GSCPI band and the watch rules triggered),
  committed as `docs/quarter-comparison.md`. The README now opens with
  that table and a short reading of what each quarter showed; a test
  fails if either copy differs from what the command gives. ([#50])
- `supply-qbr study`: a threshold study over every quarter of the extract,
  committed as `docs/threshold-study.md`. It shows the size of normal
  quarterly moves, the up, flat and down counts and next-quarter
  persistence at four candidate cutoffs per series, the watch rules at
  half and twice the cutoffs, and the GSCPI band counts. The README and
  `docs/HOW_IT_WORKS.md` explain what it says about each cutoff, including
  that freight moves at 1 percent do not persist more than chance. ([#49])
- Tamper tests that put the fault into content generation instead of the
  saved file (QoQ and YoY columns swapped, a wrong value, one ratio's rows
  for another, swapped row labels) and check that verify fails. Two more
  tests pin what verify does not catch: a true number in the wrong
  sentence, and a rounding fault in `fmt.py`. The README, `docs/DESIGN.md`
  and `docs/HOW_IT_WORKS.md` now say which figures are checked against
  what, and break the 671 checked figures down by kind. ([#48])

### Changed
- The verifier is split from one 729-line `verify.py` into the package
  `src/supply_qbr/verify/`: `report.py` (counts and JSON report),
  `reading.py` (what is read from the saved file), `truth.py` (figures
  rebuilt from DuckDB, thresholds and provenance), `checks.py` (per-slide
  checks) and `geometry.py` (layout checks). Behaviour is unchanged: the
  `--json` reports for the four committed decks are byte-identical before
  and after. `truth.py` no longer reads the saved slide, and
  `tests/test_verify_package.py` checks that it imports no python-pptx;
  the suite is now 298 tests. ([#54])

### Removed
- Tests that only checked repository presentation: the README badge,
  CHANGELOG layout, release-note table, README diagram and module table,
  and README section wording (`test_ci_badge.py`, `test_changelog.py`,
  `test_release.py`, `test_docs.py`, `test_learned.py`). The GSCPI
  points-versus-percent checks moved to `tests/test_gscpi_points.py` and
  the CI trigger check to `tests/test_repo_files.py`; the suite is now
  251 tests. ([#52])
- `dbt/.user.yml` (dbt's per-user anonymous ID) and `jobmax_project.json`
  (local tool metadata) are no longer tracked; both are in `.gitignore`
  and a test fails if either is committed again. ([#51])

### Fixed
- A malformed raw download now stops `fetch_data.py` with an error that
  names the series and line: an empty file (was a bare `StopIteration`),
  a line cut off before its value (was an `IndexError`), a `nan` or `inf`
  value (was accepted), or a second value for one month (was kept, and
  the `--check` report silently used the last one). A trailing empty
  column in the GSCPI header is ignored. ([#53])
- The verifier no longer takes the content objects' word for the numbers:
  each numeric cell of the five indicator tables is rebuilt from DuckDB
  quarter averages using its row label and column header, and each number
  in slide text must also be a value the data, the thresholds or
  provenance give, so a wrong figure made by `content.py` fails instead of
  matching itself. README and `docs/HOW_IT_WORKS.md` now say which checks
  use which source. ([#47])

## [1.0.0] - 2026-12-06

The seven-slide deck, built from a dbt-duckdb rollup and checked against
the data after it is saved. In this release:

- Seven slides on one master: executive summary, demand, inventory,
  freight, supply chain pressure, risks and watch list, method and sources.
- Example decks for four quarters in `artifacts/`: Q4 2021, Q2 2023,
  Q3 2025 and Q3 2026 (the latest complete quarter in the extract).
- `supply-qbr build`, `build-all`, `verify` (with a JSON report) and
  `dbt-report`; `scripts/fetch_data.py --check`; a Dockerfile; slide
  images from headless LibreOffice.

Measured for this release on the committed extract (data retrieved
2026-12-06), Python 3.12 on an Apple Silicon laptop:

- `dbt build`: 3 of 3 models built, 26 of 26 dbt tests passed.
- `supply-qbr build-all`: 4 of 4 decks verified. Each rebuilt deck is
  byte-identical to the committed one.
- Figures verified on the committed decks: Q4 2021 167 of 167, Q2 2023
  170 of 170, Q3 2025 167 of 167, Q3 2026 167 of 167 (671 of 671, 100.0
  percent), each with 84 chart points read back from the chart XML.
- pytest: 237 passed, 1 skipped (the LibreOffice render test, which CI's
  `render` job runs).

### Changed
- Version 1.0.0 in `pyproject.toml` and `supply_qbr.__version__`; the
  Unreleased lines below moved under this heading, and
  `docs/releases/v1.0.0.md` holds the release notes with each committed
  deck's SHA-256. ([#40])
- The README ends with "What I learned" (python-pptx chart XML, the slide
  master, why the saved deck is verified against the data, and percent
  versus points for the GSCPI, which crosses zero) and "Next steps", each
  point naming the file or test it refers to. `tests/test_learned.py` fails
  if a named file, function or test does not exist, and redoes the two GSCPI
  examples (+1,065.5% and -3,636.7% as percent, -1.21 and +1.21 points on
  the decks) by hand from `monthly.csv`. ([#39])
- The README starts with a CI status badge for `.github/workflows/ci.yml`
  on the main branch, linking to that workflow's runs on main;
  `tests/test_ci_badge.py` checks the badge URL, branch, workflow file and
  repository. ([#38])
- The README architecture diagram now shows the three dbt models and their
  tests, the seven slide builders, the verify JSON report and the Docker
  image, and the module table lists every file in `src/` (18), the dbt
  models and the scripts; `tests/test_docs.py` fails if a module or slide
  builder is missing. `docs/HOW_IT_WORKS.md` gains a step-by-step walk
  through the same path. ([#36])
- When the names of the triggered watch rules do not fit the headline box,
  the watch-list headline gives the count ("4 of 4 watch rules triggered")
  instead. Only all four do not fit: 143 characters, three lines in a
  two-line box; any three are 110 to 116 characters and are still named. ([#31])
- Each series' 12-quarter chart history is read with one range query
  instead of one query per quarter (60 queries to 5 for slide content, 109
  to 10 for verification). A missing or incomplete quarter anywhere in the
  range is still refused and named. On the committed extract the median
  content time went from 12.3 ms to 2.6 ms and verify from 35.6 ms to
  18.1 ms; the deck bytes are unchanged. ([#28])

### Added
- This changelog follows Keep a Changelog: a 0.1.0 heading for the
  foundation, an Unreleased section where every entry names its pull
  request, and a link from the README. `tests/test_changelog.py` checks the
  headings, that 0.1.0 matches the package version and that each merged
  pull request has a line. ([#37])
- `benchmarks/bench.py` reports figures checked per slide, chart points
  split into data (60) and threshold (24), and with `--checkout-runs N` the
  time from `git clone` to a verified deck (median 2.79 s over 5 runs on the
  laptop in the README, libraries already installed). The README Results
  table and `benchmarks/results.json` are re-measured on the seven-slide
  Q3 2026 deck. ([#35])
- `python scripts/render_slides.py` draws the latest committed deck with
  headless LibreOffice: `docs/slide-summary.png` and
  `docs/slide-inventory.png` (1600 x 900) and `docs/slides.gif` (all seven
  slides), now shown in the README. `docker/render.Dockerfile` provides
  LibreOffice, poppler and the Carlito font; CI has a `render` job. ([#34])
- A `Dockerfile`: `docker build -t supply-qbr .` then
  `docker run --rm -v "$PWD/out:/out" supply-qbr` runs `dbt build` (26 of
  26 tests), writes the latest deck to `out/` and verifies it (167 of 167
  figures). Library versions are pinned in `docker/constraints.txt`; the
  container's decks are byte-identical to the four in `artifacts/`. CI has a
  `docker` job that builds and runs the image. ([#33])
- `python scripts/fetch_data.py --check` downloads the five series into
  `build/check-raw/` and compares them with the committed extract: new
  months and revised values (old -> new and the change) per series, and
  whether a new quarter is now complete for all five so it can be reported.
  The extract is not changed. On 2026-12-06 it found no new months or
  revisions; the latest complete quarter stays 2026Q3. ([#32])
- `supply-qbr verify` checks the layout of every slide: each shape and the
  master's data label lie on the slide, no two overlap (tables taken at the
  height their wrapped cells grow to), and each text box's text fits it,
  estimated from font size and box size (the headline box holds 134
  characters at 26 pt). The four committed decks pass; a deck with a
  228-character headline fails. ([#31])
- `supply-qbr verify DECK --json report.json` writes a per-slide report:
  text figures, table cells and chart points checked, how many matched, the
  percent matched and the errors, with deck totals (schema in
  docs/verify-report.schema.json). The console output now splits each
  slide's count the same way. CI writes a report for every committed deck
  and uploads them as an artifact; each deck checks 100.0 percent (167, 170,
  167 and 167 figures). ([#30])
- `supply-qbr build-all --quarters 2021Q4,2023Q2,2025Q3,latest` builds and
  verifies several quarters' decks from one dbt build; the content of every
  deck is computed before any file is written. Example decks for Q4 2021
  (supply chain pressure peak), Q2 2023 (inventory build) and Q3 2025 are
  committed next to Q3 2026, and tests check each one's headline against
  hand-worked figures and that all four keep the same seven-slide format. ([#29])
- Rebuilding the same quarter from the same data now writes a byte-identical
  .pptx: zip entries are stamped with the data retrieval date in a fixed
  order, and each chart's embedded workbook has its created and modified
  dates pinned to that date. A test compares the SHA-256 of two builds, and
  `benchmarks/bench.py` reports whether all its builds were identical. ([#27])
- The quarterly rollup is now a dbt-duckdb project (dbt/): a staging model
  over monthly.csv and quarterly and quarter coverage models, with 26 dbt
  tests (not null, unique series and month, unique series and quarter,
  known series, a plausible range for each series, and a custom test that
  every reported quarter has three months). `supply-qbr build` and
  `verify` run `dbt build` first and print how many dbt tests passed, or
  read an already built file with `--db`; `supply-qbr dbt-report` prints
  the counts from dbt's run_results.json. CI runs `dbt build`. ([#26])
- Method and sources slide: a full-width native table of each series' code,
  publisher, unit, licence, retrieval date and vintage (the GSCPI release
  read, or "Latest at retrieval" for FRED), the calculation steps below it,
  and download URLs and checksums in the notes. The verifier rebuilds each
  row from sources.py and provenance.json. The deck now has all seven
  slides; the Q3 2026 deck checks 167 of 167 figures. ([#25])
- An incomplete or malformed provenance.json is refused with a clear error
  instead of a traceback. ([#25])
- Risks and watch list slide: four written rules (stock building while
  orders fall, inventory ratio up two quarters, freight down two quarters,
  GSCPI above +1.0) list each triggered item with the readings and
  thresholds that tripped it in a table, or "No rule triggered". The
  verifier re-reads each reading from DuckDB and re-tests its threshold. The
  deck now has six slides. ([#24])
- Pressure slide: a native line chart of the New York Fed GSCPI for 12
  quarters with the reported quarter in the accent colour and the +1.0 and
  -1.0 thresholds drawn as dashed constant chart series, a prior/current
  quarter table with QoQ and YoY change in points, a count of quarters
  outside the band, and notes explaining standard deviations. The verifier
  checks every threshold point against the thresholds in findings.py. The
  deck now has five slides. ([#23])
- Freight slide: a native line chart of the freight Transportation Services
  Index (TSIFRGHT) for 12 quarters with the reported quarter marked in the
  accent colour, a prior/current quarter table with QoQ and YoY percent, the
  freight finding (1 percent threshold) as headline and speaker notes. The
  deck now has four slides. ([#22])
- Demand slide: a native clustered column chart of manufacturers' new orders
  (AMTMNO) for 12 quarters in $bn with the reported quarter in the accent
  colour, a prior/current quarter table with QoQ and YoY percent, the orders
  finding as headline and speaker notes. The deck now has three slides. ([#21])
- The verifier checks each chart's type and which point is in the accent
  colour, and compares column values read from the chart XML with DuckDB. ([#21])

## [0.1.0] - 2026-12-06

The foundation, committed on `main` before the first pull request (up to
commit e392319).

### Added
- `scripts/fetch_data.py` downloads the five public series (four from FRED,
  the New York Fed GSCPI from its CSV of monthly releases) into a dated raw
  folder with SHA-256 checksums, and writes the committed 2018+ extract and
  `provenance.json`.
- Parsers for the FRED and GSCPI CSVs and a series registry with code,
  publisher, unit and licence for each series.
- A DuckDB rollup of months into quarter averages with quarter-over-quarter
  and year-over-year change that refuses a quarter with fewer than three
  months.
- One formatting module for every number on a slide, and findings rules with
  written thresholds that turn the numbers into the headline sentences.
- A 16:9 slide master with one content layout and a "public data, not
  company data" label.
- Two slides, executive summary and inventory, with a native line chart of
  the two inventories-to-sales ratios, a quarter table and speaker notes.
- `supply-qbr build` and `supply-qbr verify`: the verifier reopens the saved
  .pptx and compares text figures, table cells and chart points with DuckDB.
  The committed Q3 2026 deck checks 58 of 58 figures (23 on the summary
  slide, 35 on the inventory slide including 24 chart points).
- `benchmarks/bench.py`, a GitHub Actions workflow on push and pull request,
  the README, `docs/HOW_IT_WORKS.md` and `docs/ROADMAP.md`; 48 tests.

[Unreleased]: https://github.com/victorashkar/supply-qbr-decks/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/victorashkar/supply-qbr-decks/compare/e392319...v1.0.0
[0.1.0]: https://github.com/victorashkar/supply-qbr-decks/tree/e392319
[#55]: https://github.com/victorashkar/supply-qbr-decks/pull/55
[#54]: https://github.com/victorashkar/supply-qbr-decks/pull/54
[#53]: https://github.com/victorashkar/supply-qbr-decks/pull/53
[#52]: https://github.com/victorashkar/supply-qbr-decks/pull/52
[#51]: https://github.com/victorashkar/supply-qbr-decks/pull/51
[#50]: https://github.com/victorashkar/supply-qbr-decks/pull/50
[#49]: https://github.com/victorashkar/supply-qbr-decks/pull/49
[#48]: https://github.com/victorashkar/supply-qbr-decks/pull/48
[#47]: https://github.com/victorashkar/supply-qbr-decks/pull/47
[#40]: https://github.com/victorashkar/supply-qbr-decks/pull/40
[#39]: https://github.com/victorashkar/supply-qbr-decks/pull/39
[#38]: https://github.com/victorashkar/supply-qbr-decks/pull/38
[#37]: https://github.com/victorashkar/supply-qbr-decks/pull/37
[#36]: https://github.com/victorashkar/supply-qbr-decks/pull/36
[#35]: https://github.com/victorashkar/supply-qbr-decks/pull/35
[#34]: https://github.com/victorashkar/supply-qbr-decks/pull/34
[#33]: https://github.com/victorashkar/supply-qbr-decks/pull/33
[#32]: https://github.com/victorashkar/supply-qbr-decks/pull/32
[#31]: https://github.com/victorashkar/supply-qbr-decks/pull/31
[#30]: https://github.com/victorashkar/supply-qbr-decks/pull/30
[#29]: https://github.com/victorashkar/supply-qbr-decks/pull/29
[#28]: https://github.com/victorashkar/supply-qbr-decks/pull/28
[#27]: https://github.com/victorashkar/supply-qbr-decks/pull/27
[#26]: https://github.com/victorashkar/supply-qbr-decks/pull/26
[#25]: https://github.com/victorashkar/supply-qbr-decks/pull/25
[#24]: https://github.com/victorashkar/supply-qbr-decks/pull/24
[#23]: https://github.com/victorashkar/supply-qbr-decks/pull/23
[#22]: https://github.com/victorashkar/supply-qbr-decks/pull/22
[#21]: https://github.com/victorashkar/supply-qbr-decks/pull/21
