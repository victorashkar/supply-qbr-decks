# supply-qbr-decks

[![CI](https://github.com/victorashkar/supply-qbr-decks/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/victorashkar/supply-qbr-decks/actions/workflows/ci.yml?query=branch%3Amain)

Builds a quarterly business review (QBR) PowerPoint deck about the US supply
chain from five public indicators, and then reopens the saved .pptx and
checks its numbers: chart points and indicator-table cells are worked out
again from the data, and each number in the text must be a true value for
that slide's indicators (not necessarily the one its sentence names; see
Limitations).

All data is public (US Census Bureau and Bureau of Transportation Statistics
series republished by FRED, and the New York Fed's Global Supply Chain
Pressure Index). The decks describe the US economy, not any company. They are
not any employer's work, data or results.

Status: version 1.0.0, released 2026-12-06. The pipeline runs end to end
for all seven slides (executive summary, demand, inventory, freight, supply
chain pressure, risks and watch list, and method and sources), and example
decks for four quarters are committed. Across the four, 671 figures are
checked and all match: 336 chart points (240 quarter averages compared with
DuckDB, 96 threshold-line points compared with the thresholds in
`findings.py`), 172 table cells (140 indicator-table cells rebuilt from
DuckDB, 8 watch-list cells re-read from DuckDB, 24 sources-table cells
rebuilt from `sources.py` and the download record) and 163 numbers in
slide text, each checked to be one of the values the data gives for that
slide. The release notes are in
[docs/releases/v1.0.0.md](docs/releases/v1.0.0.md), the plan that led here
in [docs/ROADMAP.md](docs/ROADMAP.md), and what each pull request changed
in [CHANGELOG.md](CHANGELOG.md).

![Executive summary slide of the Q3 2026 deck](docs/slide-summary.png)

![Inventory slide of the Q3 2026 deck: native line chart of the two inventories-to-sales ratios, quarter table and notes](docs/slide-inventory.png)

*The executive summary and inventory slides of `artifacts/supply-qbr-2026Q3.pptx`,
drawn by headless LibreOffice with `python scripts/render_slides.py`. All
seven slides, three seconds each:*

![All seven slides of the Q3 2026 deck in turn](docs/slides.gif)

![Terminal output of building and verifying the Q3 2026 deck](docs/verify-output.svg)

*Real output of the two commands shown, captured by `python scripts/capture_terminal.py`.*

## Problem

Analysts are often asked each quarter for a short executive deck: what
happened to demand, inventory and freight, and how much pressure the supply
chain was under. These decks are usually rebuilt by hand. Charts get pasted
in as pictures, numbers drift away from the source, and the wording of the
story changes from quarter to quarter.

This project makes the deck a build output. Every number on a slide comes
from a dbt-built, tested SQL table over the downloaded data, every chart is a native editable
PowerPoint chart, every slide has speaker notes that say how the figures
were calculated, and a verifier fails the build if a chart point or table
cell does not match the data, or if a number in the text is not one of the
values the data gives for that slide.

## Approach

1. **Fetch** five monthly series, keep the raw downloads with SHA-256
   checksums, and write a small tidy extract (2018 onward) that is committed
   so everything runs offline. Sources, licences and the retrieval date are in
   [docs/DATA.md](docs/DATA.md).
2. **Roll up** to quarters in a dbt-duckdb project (`dbt/`): a staging
   model over the extract, then quarter average, change on the previous
   quarter and on the same quarter a year earlier. A quarter with fewer than
   three months of data is refused, not reported. `dbt build` writes one
   DuckDB file and runs 26 schema tests on it: not null, unique series and
   month, unique series and quarter, known series codes, a plausible range
   for each series (for example new orders $200bn to $1,000bn a month), and
   a custom test that every reported quarter rests on exactly three months.
   The deck builder opens that file read-only.
3. **Findings**: rules with written thresholds turn the numbers into
   sentences, for example "rose/fell" only when new orders move by at least
   1 percent, otherwise "roughly flat". Four watch rules (stock building while
   orders fall, inventory ratio up two quarters, freight down two quarters,
   GSCPI above +1.0) fill the watch list with the readings that tripped them.
   `supply-qbr study` measures what those cutoffs do on every quarter of
   the extract (see [Why these thresholds](#why-these-thresholds)).
4. **Content, then rendering**: slide content (headline, table cells, chart
   series, notes, the list of figures each slide may show) is computed first,
   then drawn with python-pptx on one slide master.
5. **Verify**: the saved file is reopened and checked twice over. First
   against the content of step 4, which catches a hand edit to the saved
   file. Then against values `verify.py` works out on its own from DuckDB,
   the thresholds and provenance, without `content.py`, which catches a
   wrong number that step 4 itself produced:
   - chart points are read back from the chart XML and compared with the
     DuckDB quarter averages; the GSCPI threshold lines with the thresholds
     in `findings.py`;
   - each numeric cell of the five indicator tables is rebuilt from DuckDB
     using its row label (which series) and column header (which quarter,
     QoQ or YoY), with the change worked out from the two quarter averages;
   - each number in slide text must be a level or change of one of the
     slide's series around the reported quarter, a threshold, a count
     recomputed from the data, or a provenance date. This shows the number
     is a true one; which sentence it sits in is checked against step 4 only;
   - each watch-list reading is read again from DuckDB by series, quarter
     and field (which reading a row shows comes from step 4) and re-tested
     against its threshold;
   - each row of the method and sources table is rebuilt from `sources.py`
     and `data/extract/provenance.json` and compared cell by cell.

   The verifier
   counts text figures, table cells and chart points per slide;
   `supply-qbr verify DECK --json report.json` writes those counts, the
   percent matched and every error to a JSON file
   ([schema](docs/verify-report.schema.json)). The same pass checks the
   layout: every shape lies on the slide, no two overlap (a table taken at
   the height its wrapped cells grow it to), and the text of each box fits
   it, estimated from the font size and the box size (`layout.py`).

   `tests/test_verify_tamper.py` checks the second half of that claim by
   putting the fault into content generation rather than the saved file:
   the rows `content.py` reads come back with the QoQ and YoY columns
   swapped, with a wrong new orders or freight value, or with one ratio's
   rows in place of the other, or `content.py` names the two ratio rows the
   wrong way round. The deck then agrees with its own content, and each
   case still fails verify, with the exact cells, points and text numbers
   listed in the test.

## Architecture

```mermaid
flowchart LR
    subgraph fetch ["Fetch (needs internet, optional)"]
        A["FRED CSV x4<br/>NY Fed GSCPI CSV"] -->|"scripts/fetch_data.py<br/>fetch.py, parse.py"| B["data/raw/date<br/>manifest.json checksums"]
        B --> C["data/extract/monthly.csv<br/>provenance.json (committed)"]
    end
    subgraph dbt ["dbt build (dbt_build.py)"]
        S["staging/stg_monthly"] --> Q["marts/quarterly"]
        S --> V["marts/quarter_coverage"]
        T["26 schema and custom tests"]
    end
    C --> S
    Q --> D[("build/warehouse.duckdb")]
    V --> D
    T -.->|"checks"| D
    D -->|"warehouse.py<br/>one range query per series"| W["12-quarter history"]
    W --> E["findings.py<br/>threshold rules, watch list"]
    D -->|"all quarters"| ST["study.py: supply-qbr study<br/>docs/threshold-study.md"]
    E -.->|"same rules and cutoffs"| ST
    W --> CMP["compare.py: supply-qbr compare<br/>docs/quarter-comparison.md"]
    E -.->|"same rules"| CMP
    subgraph content ["content.py build_content: seven slide builders"]
        S1["1 summary_slide"]
        S2["2 demand_slide"]
        S3["3 inventory_slide"]
        S4["4 freight_slide"]
        S5["5 pressure_slide"]
        S6["6 watch_slide"]
        S7["7 method_slide"]
    end
    W --> content
    E --> content
    C -->|"provenance.py"| S7
    content -->|"fmt.py numbers"| G["render.py + template.py<br/>python-pptx, one master"]
    G -->|"repro.py pins dates"| H["artifacts/supply-qbr-quarter.pptx"]
    H --> I["verify.py + layout.py<br/>reopen and compare"]
    D --> I
    I --> J["verify: N of N figures match"]
    I -->|"--json"| K["report.json<br/>docs/verify-report.schema.json"]
    H --> R["scripts/render_slides.py<br/>LibreOffice PNG and GIF"]
    subgraph docker ["Dockerfile: python:3.12-slim, docker/constraints.txt"]
        X["supply-qbr build --quarter latest --out /out"]
    end
    X -.->|"same steps, deck written to /out"| H
```

`cli.py` drives the path from the extract onward: `supply-qbr build` runs
`dbt build`, computes the seven slides, writes the deck and verifies it;
`supply-qbr verify DECK --json report.json` repeats the last step on a saved
deck and writes the per-slide counts. The `Dockerfile` runs the same
`supply-qbr build` inside a container with pinned library versions.

| Module | One job |
|---|---|
| `src/supply_qbr/__init__.py` | Package description and version number |
| `src/supply_qbr/__main__.py` | Lets `python -m supply_qbr` run the same commands as `supply-qbr` |
| `src/supply_qbr/sources.py` | The five series: URL, publisher, unit, licence |
| `src/supply_qbr/parse.py` | FRED and GSCPI CSV files to (series, month, value) rows |
| `src/supply_qbr/fetch.py` | Download with checksums; write the trimmed extract and provenance |
| `src/supply_qbr/refresh.py` | Compares a fresh download with the extract: new months, revised values, newly complete quarter |
| `src/supply_qbr/provenance.py` | Read and validate `provenance.json` (dates, row count, checksums) |
| `dbt/models/staging/stg_monthly.sql` | Types the committed extract: one row per series and month, nothing cleaned |
| `dbt/models/marts/quarterly.sql` | Quarter average, change on the previous quarter and on a year earlier, complete quarters only |
| `dbt/models/marts/quarter_coverage.sql` | How many months each quarter has, so an incomplete quarter can be named |
| `dbt/models/schema.yml` | The schema tests on those three models |
| `dbt/tests/generic/*.sql` | Custom tests: unique column pairs, range per series, three months per quarter |
| `src/supply_qbr/dbt_build.py` | Runs `dbt build` and counts models built and dbt tests passed |
| `src/supply_qbr/warehouse.py` | Reads the dbt-built DuckDB file, one query per series for a chart's history; refuses gaps and incomplete quarters |
| `src/supply_qbr/fmt.py` | The only place numbers are rounded and formatted for slides |
| `src/supply_qbr/findings.py` | Rules and thresholds that produce the sentences and the watch list |
| `src/supply_qbr/compare.py` | The four example quarters side by side: levels, changes, GSCPI band and watch rules (`docs/quarter-comparison.md`, the README's first table) |
| `src/supply_qbr/study.py` | Threshold study: what the cutoffs in `findings.py` do on every quarter of the extract (`docs/threshold-study.md`) |
| `src/supply_qbr/content.py` | What each slide says and shows, as plain data: `summary_slide`, `demand_slide`, `inventory_slide`, `freight_slide`, `pressure_slide`, `watch_slide`, `method_slide`, joined by `build_content` |
| `src/supply_qbr/template.py` | The 16:9 slide master, layout and fixed regions |
| `src/supply_qbr/render.py` | Draws content as native charts, tables, text and notes |
| `src/supply_qbr/repro.py` | Pins zip entry times and chart workbook dates so a rebuild gives the same bytes |
| `src/supply_qbr/layout.py` | Character budgets from font and box size; shapes on the slide and not overlapping |
| `src/supply_qbr/verify.py` | Reopens a saved deck and checks it against the data and the layout; writes the JSON report |
| `src/supply_qbr/cli.py` | `supply-qbr build`, `build-all`, `verify` (with `--json`), `dbt-report` and `study` |
| `docs/verify-report.schema.json` | JSON Schema of the file `supply-qbr verify --json` writes |
| `scripts/fetch_data.py` | Command-line wrapper for `fetch.py` and, with `--check`, `refresh.py` |
| `scripts/render_slides.py` | Draws the latest committed deck as PNG and GIF with headless LibreOffice |
| `scripts/capture_terminal.py` | Runs the build and verify commands and saves their output as `docs/verify-output.svg` |
| `benchmarks/bench.py` | Times each stage and counts figures per slide for the Results section |
| `Dockerfile`, `docker/constraints.txt` | One-command build and verify with the library versions the committed decks were made with |
| `docker/render.Dockerfile` | LibreOffice, poppler and Carlito for `scripts/render_slides.py` |

## Results

Measured on the committed extract (data retrieved 2026-12-06), latest
complete quarter Q3 2026, all seven slides, on an Apple Silicon laptop
(arm64), Python 3.12, with this command:

```
python benchmarks/bench.py --runs 10 --checkout-runs 5 --json benchmarks/results.json
```

| Measure | Value |
|---|---|
| dbt tests passed on the extract | 26 of 26 (3 of 3 models built) |
| Figures checked by the verifier (40 text, 43 table cells, 84 chart points) | 167 of 167 match |
| Chart points read back from chart XML and matched | 84 (60 data, 24 threshold) |
| Slides on the single master's layout | 7 of 7 |
| Picture shapes (pasted charts) | 0 |
| Median time: `dbt build` (models and tests) and open the file | 2,426.0 ms |
| Median time: compute slide content | 2.6 ms |
| Median time: write the .pptx (including pinning its dates) | 42.2 ms |
| Median time: reopen and verify | 25.5 ms |
| Median total per deck | 2,499.7 ms |
| Fresh checkout to verified deck (`git clone`, then `supply-qbr build`), 5 runs | median 2.79 s (2.65 to 2.95 s) |
| Deck size | 67,353 bytes |
| Distinct SHA-256 values over the 10 builds | 1 (byte-identical, same as the committed deck) |

Figures checked on each slide of that deck (the verifier's own counts,
also in `benchmarks/results.json` under `per_slide`):

| Slide | Text figures | Table cells | Chart points | Matched |
|---|---|---|---|---|
| 1 summary | 8 | 15 | 0 | 23 of 23 |
| 2 demand | 3 | 4 | 12 | 19 of 19 |
| 3 inventory | 3 | 8 | 24 | 35 of 35 |
| 4 freight | 3 | 4 | 12 | 19 of 19 |
| 5 pressure | 9 | 4 | 36 | 49 of 49 |
| 6 watch | 8 | 2 | 0 | 10 of 10 |
| 7 method | 6 | 6 | 0 | 12 of 12 |

The pressure slide carries the most checks: 12 GSCPI points plus the +1.0
and -1.0 threshold lines (12 points each), each compared with DuckDB or
with the thresholds in `findings.py`. The watch slide's 2 table cells are
the one triggered rule's reading (1.18) and its threshold (+1.0).

The fresh-checkout time clones this repository's last commit into an empty
temporary folder and runs `supply-qbr build --quarter latest` there, from
the clone's own code, dbt project and extract, until the verify line
reports every figure matched. It does not include installing the Python
libraries, which were already installed; on the laptop above that one-off
`pip install` depends on the network and the pip cache, so it is not
timed. All five clones wrote a deck with the same SHA-256 as
`artifacts/supply-qbr-2026Q3.pptx`. The 0.3 s over the in-process total is
the clone plus starting Python and importing the libraries.

The verify median here (25.5 ms) is higher than the 18.1 ms in the table
below because the verifier does more since that run: it now also checks
the layout (every shape on the slide, no overlaps, text fitting its box)
and counts figures per slide. `dbt build` is still about 97% of the total.

Moving the rollup into dbt made the build slower overall: starting dbt in
its own process and running 26 tests takes about 2.5 s, against 19.7 ms to
load the CSV into an in-memory database before. Content and verify got
faster (91.4 ms to 12.1 ms and 174.2 ms to 35.1 ms in that run) because they now read
a stored quarterly table instead of a view that was recomputed on every
query.

Fetching each chart's 12 quarters in one query per series instead of one
query per quarter cut the database queries for slide content from 60 to 5
and for verification from 109 to 10 (counted by wrapping the DuckDB
connection). Two benchmark runs of 10 builds on the same machine, the first
on the per-quarter code and the second on the range query:

| Median time | Per-quarter queries | One query per series |
|---|---|---|
| Compute slide content | 12.3 ms | 2.6 ms |
| Reopen and verify | 35.6 ms | 18.1 ms |
| `dbt build` and open the file | 2,511.4 ms | 2,525.9 ms |
| Total per deck | 2,607.0 ms | 2,600.6 ms |

The deck is unchanged (same SHA-256, b64d0dd9...). The 95.8 ms content time
that prompted this change was measured before the rollup moved into a
stored dbt table; by the time of the change that table had already brought
it down to about 12 ms. The total barely moves because `dbt build` is
about 97% of it.

Rebuilding the same quarter now writes the same file, byte for byte. Before,
slide text and chart values matched but the bytes did not: python-pptx
stamps each zip entry with the time it was written, and each chart's
embedded Excel workbook records its own creation time. `repro.py` rewrites
the saved file with all of those set to the data retrieval date
(2026-12-06), so a changed hash means changed content. The 10 benchmark
builds, each a few seconds apart, have one SHA-256 between them
(b64d0dd9...), the same as `artifacts/supply-qbr-2026Q3.pptx`.

What the Q3 2026 deck says (from `artifacts/supply-qbr-2026Q3.pptx`):
manufacturers' new orders averaged $668.8bn a month, up 1.2% on Q2 2026 and
9.8% on Q3 2025 (the demand slide's 12 columns run from $594.5bn in Q4 2023
to $668.8bn in Q3 2026); the total business inventories-to-sales ratio held at about
1.35 months of sales (0.07 lower than a year earlier); the freight index fell
1.0% on the quarter, from 136.8 to 135.3 (2000 = 100), and 2.2% on the year;
and the GSCPI averaged 1.18 standard deviations, down from 1.60 in Q2 2026
but still above the +1.0 threshold the deck uses for "well above its long-run
average"; 2 of the last 12 quarters were above +1.0 and none below -1.0.
The watch list has 1 of 4 rules triggered: supply chain pressure high (GSCPI
1.18, above +1.0). Freight does not trigger "down two quarters" because it
fell 0.9% in Q2 2026 (under the 1 percent threshold) before falling 1.0% in Q3.
The method and sources slide lists the five series with their publishers,
units and licences, the retrieval date 2026-12-06 and the GSCPI vintage
2026-12-01, and states the extract as 528 rows from 2018-01-01.

## Why these thresholds

The findings rules call a quarter-over-quarter move "flat" below a fixed
cutoff: 0.01 months of sales for the inventories-to-sales ratio, 1 percent
for new orders and the freight index; the GSCPI is "high" above +1.0. The
study below checks those cutoffs against every complete quarter in the
committed extract (34 quarters with a change, Q2 2018 to Q3 2026). It is
reproducible with one command, and its output is committed as
[docs/threshold-study.md](docs/threshold-study.md);
`tests/test_study.py` regenerates it and fails if it differs.

```
supply-qbr study --out docs/threshold-study.md
```

For each series it reports the quartiles of the absolute quarterly change,
the up, flat and down counts at four candidate cutoffs, how often a move is
followed by a move the same way the next quarter (against what chance
would give with the same up, flat and down counts), and how many quarters
each watch rule fires on at half, the chosen and twice the cutoffs, using
the same rule functions the deck uses. What it shows:

- **Inventories-to-sales ratio, 0.01.** The ratio is published to two
  decimals, so a quarter average moves in steps of 0.01 / 3; 0.01 is three
  such steps, not a single one-month tick. The median absolute change is
  0.017 and the cutoff calls 11 of 34 quarters flat. At 0.01, 11 of 23
  moves were followed by a move the same way (48%, against 35% by chance).
- **New orders, 1 percent.** The cutoff sits at the 25th percentile of the
  absolute change (0.95%), so about the quietest quarter in four is flat
  (9 of 34). Moves carry on: 15 of 24 (62%, against 42% by chance).
- **Freight index, 1 percent.** The cutoff is the median absolute change
  (0.99%), so 18 of 34 quarters are flat. Freight moves do not carry on in
  this extract: 3 of 15 (20%) were followed by a move the same way,
  against 24% by chance, and at 0.5% it is 7 of 23 (30%) against 36%. So
  "freight down two quarters" fires only on Q1 and Q2 2020, and the
  freight sentence should be read as one quarter's move, not a trend.
- **GSCPI, +1.0.** The New York Fed scales the index to mean 0 and
  standard deviation 1 over its whole history (the newest vintage column
  in the raw download, September 1997 to November 2026, has mean 0.00 and
  standard deviation 1.00), so +1.0 is one standard deviation. The extract is not a
  typical stretch: its quarter averages have mean 0.81 and standard
  deviation 1.32, and 13 of 35 quarters are above +1.0 (Q1 2020 to Q4 2022
  except Q4 2020, plus Q2 and Q3 2026). The deck uses the published scale,
  so "high" means high against 1997 onward, not against 2018 onward.
- **Watch rules.** At the chosen cutoffs, over 34 quarters: stock building
  as orders fall 4, inventory ratio up two quarters 9, freight down two
  quarters 2, supply chain pressure high 13. Halving every cutoff gives
  6, 12, 3 and 15; doubling gives 1, 5, 0 and 6.

The cutoffs were kept as they were: the study describes them, it does not
fit them. 34 quarters with one pandemic in them is a small sample, and the
persistence shares are counts, not significance tests.

## Example decks for four quarters

`artifacts/` holds decks for four quarters, all written by
`supply-qbr build-all` from the committed extract. The format is the same
in each (seven slides, same order, same layout); the headlines and watch
list come out of the same rules applied to different numbers:

| Deck | Summary headline | Watch list | Figures verified |
|---|---|---|---|
| Q4 2021 (pressure peak) | new orders up 4.4%, inventory ratio flat at 1.29, supply chain pressure high at 4.23 | supply chain pressure high | 167 of 167 |
| Q2 2023 (inventory build) | new orders flat, inventory ratio up again to 1.44, supply chain pressure low at -1.32 | inventory ratio up two quarters | 170 of 170 |
| Q3 2025 | new orders down 1.1%, inventory ratio down to 1.42, supply chain pressure near normal at -0.03 | no rule triggered | 167 of 167 |
| Q3 2026 (latest) | new orders up 1.2%, inventory ratio flat at 1.35, supply chain pressure high at 1.18 | supply chain pressure high | 167 of 167 |

Per-deck counts from the JSON reports
(`supply-qbr verify artifacts/supply-qbr-<quarter>.pptx --db build/warehouse.duckdb --json build/verify/<quarter>.json`):

| Deck | Text figures | Table cells | Chart points | Matched | Percent |
|---|---|---|---|---|---|
| Q4 2021 | 40 | 43 | 84 | 167 of 167 | 100.0 |
| Q2 2023 | 41 | 45 | 84 | 170 of 170 | 100.0 |
| Q3 2025 | 42 | 41 | 84 | 167 of 167 | 100.0 |
| Q3 2026 | 40 | 43 | 84 | 167 of 167 | 100.0 |

The chart points are the same in every deck (four charts of 12 quarters, two
series on the inventory chart and two threshold lines on the pressure
chart). The other counts move with the story: the watch-list table has 4
numeric cells in Q2 2023, 2 in Q4 2021 and Q3 2026, and none in Q3 2025,
where no rule triggered; the inventory slide text has one more number in
Q2 2023 and Q3 2025, and the Q3 2025 summary text one more. CI writes these reports for the four committed
decks and uploads them as the `verify-reports` artifact of each run.

Q4 2021 has the highest quarterly GSCPI in the extract. In Q2 2023 the
all-business inventories-to-sales ratio rose from 1.41 to 1.42 to 1.44
over three quarters.

`build-all` runs the dbt build once and then writes and verifies every
deck. Four runs of the default four decks on the laptop above took 2.8 to
3.3 s each (wall clock, dbt build included), against a 2.6 s median for one
deck in the benchmark. The Q3 2026 deck it writes is byte-identical to the
one committed before. The earliest quarter that can be built is Q4 2020,
because the charts need 12 quarters and the extract starts in Q1 2018.
`tests/test_artifacts.py` verifies every committed deck, rebuilds all four
and compares them entry by entry, and checks each headline against figures
worked out by hand from `monthly.csv`.

## Text fits its box

PowerPoint raises no error when a headline is longer than its box; it lets
the text run over the chart. The verifier estimates how much text each box
holds: a character is taken as half the font size wide, a line as 1.2 times
the font size tall, less the default inner margins (0.1 in left and right,
0.05 in top and bottom), with word-by-word wrapping. For the 12.33 x 1.0 in
headline box at 26 pt that is 67 characters per line and 2 lines, a budget
of 134 characters.

On the four committed decks every shape is on the slide and none overlap.
The closest fits, measured on those decks:

| Box | Text | Room |
|---|---|---|
| Longest headline (pressure slide, Q3 2025) | 130 characters | budget 134 |
| Method and sources steps, 12 pt | 803 characters, needs 98.4% of the box height | 2.15 in box |
| Method and sources table | grows from 2.17 in to 2.53 in as cells wrap | 0.22 in above the steps text |

The check found one real overflow: with all four watch rules triggered, the
watch headline listing them was 143 characters, three lines in a two-line
box. It now gives the count ("Watch next after Q4 2024: 4 of 4 watch rules
triggered") when the names do not fit. A test renders a deck with a
deliberately long headline (228 characters) and checks that verify fails on
that slide only, with every figure still matching.

## How to run

Requires Python 3.10 or newer.

```
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest -q                                   # 282 tests, offline (1 skipped without LibreOffice)
supply-qbr build --quarter latest           # runs dbt build, writes artifacts/supply-qbr-<quarter>.pptx and verifies it
supply-qbr build-all                        # one dbt build, then the four example decks in artifacts/
supply-qbr build-all --quarters 2020Q4,latest   # 2020Q4 is the earliest with 12 quarters of chart history
supply-qbr verify artifacts/supply-qbr-2026Q3.pptx
supply-qbr verify artifacts/supply-qbr-2026Q3.pptx --json build/verify/2026Q3.json   # per-slide report as JSON
mkdir -p build                                         # dbt-duckdb does not create this folder itself
dbt build --project-dir dbt --profiles-dir dbt         # or run dbt yourself: writes build/warehouse.duckdb
supply-qbr dbt-report dbt/target/run_results.json      # dbt build: 3 of 3 models built, 26 of 26 dbt tests passed
supply-qbr build --db build/warehouse.duckdb           # build from that file without rerunning dbt
supply-qbr study --out docs/threshold-study.md         # rerun the threshold study (runs dbt build first)
supply-qbr compare --out docs/quarter-comparison.md   # the four example quarters side by side (runs dbt build first)
python scripts/fetch_data.py --check        # optional: list new months, revisions and a newly complete quarter (needs internet)
python scripts/fetch_data.py                # optional: download fresh data and rewrite the extract (needs internet)
python benchmarks/bench.py --runs 10
python benchmarks/bench.py --runs 10 --checkout-runs 5   # also time git clone to verified deck
```

### Slide images

```
python scripts/render_slides.py             # needs soffice (LibreOffice) and pdftoppm (poppler) on PATH
```

It takes the latest deck in `artifacts/` (by the quarter in its file name),
has LibreOffice convert it to PDF, draws each page as a 1600 x 900 PNG
(120 dpi) and picks slides by the section label printed on them. It writes
`docs/slide-summary.png`, `docs/slide-inventory.png`, `docs/slides.gif`
(960 x 540, all seven slides) and `docs/slide-render.json`, which records the
SHA-256 of the deck the images came from; a test checks that it is the
committed deck. Without LibreOffice installed, run the same script in the
render image (Debian's LibreOffice, poppler and the Carlito font):

```
docker build -f docker/render.Dockerfile -t supply-qbr-render .
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD:/repo" supply-qbr-render
```

The committed images were made this way with LibreOffice 26.8.3.1 on the
laptop above; three runs took 1.87 to 1.94 s each and wrote byte-identical
PNGs and GIF. CI's `render` job installs LibreOffice on Ubuntu, renders the
deck into `build/render/` and uploads it as the `rendered-slides` artifact.
After a new quarter's deck is committed, rerun the script and commit the
images.

The render showed one thing the verifier cannot see: on the pressure slide
the quarter labels sit on the zero line inside the chart, because the GSCPI
goes negative and the category axis crosses at zero, so the labels run
across the line where it dips below zero. The layout check only measures
shapes and text boxes, not what is drawn inside a chart.

### With Docker

From a fresh checkout, with only Docker installed:

```
docker build -t supply-qbr .
mkdir -p out
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/out:/out" supply-qbr
```

The container runs `dbt build` on the committed extract, writes the latest
quarter's deck to `out/` and reopens it to verify it. Output on the laptop
above (colima, linux/arm64 image, Python 3.12):

```
dbt build: 3 of 3 models built, 26 of 26 dbt tests passed
built /out/supply-qbr-2026Q3.pptx (7 slides)
verify: 167 of 167 figures match
```

Three runs took 3.00 to 3.11 s each. The image is 214 MB (python:3.12-slim
plus the pinned libraries in `docker/constraints.txt`, the versions the
committed decks were written with). The deck it writes has the same SHA-256
as `artifacts/supply-qbr-2026Q3.pptx` (b64d0dd9...), and
`docker run ... supply-qbr build-all --out /out` writes four decks that are
byte-identical to the four in `artifacts/`. Any other `supply-qbr` command
can follow the image name. `--user` makes the deck owned by you rather than
root. CI builds the image, runs it and fails unless both lines above report
every test and figure passing.

Open the .pptx in PowerPoint: the demand column chart and the inventory,
freight and pressure line charts are native charts (the pressure chart's
dashed +1.0 and -1.0 lines are two more series in the same sheet) (right-click, Edit Data opens the embedded
sheet) and the notes pane holds the calculation for every slide. How each indicator and calculation works is
explained in plain language in [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md).

## Limitations

- The watch rules are fixed at four and the 'two quarters' rules look only
  at the last two quarters; a rule that just missed its threshold is not
  shown.
- Byte-identical rebuilds rely on the same library versions: a different
  python-pptx, XlsxWriter or zlib can write the same content as different
  bytes. The committed-deck test therefore compares each zip entry
  uncompressed; the whole-file SHA-256 comparison runs on one machine.
- The Docker image copies the committed extract in at build time; to build
  from freshly fetched data, run `scripts/fetch_data.py` first and rebuild
  the image. The byte-for-byte match with `artifacts/` was seen on a
  linux/arm64 image; on another platform the verify line is the check.
- What the verifier does not prove, each pinned by a test in
  `tests/test_verify_tamper.py`. A number in slide text is checked to be one
  of the true values for the slide's indicators (this quarter, last quarter,
  a year earlier, or a change between them), not the one its sentence
  names: with the QoQ and YoY columns swapped, "new orders rose 7.0% on the
  previous quarter" passes the text check, because 7.0% is the true
  year-on-year change; that deck fails only on its tables. Rounding goes
  through `fmt.py` on both sides, so a rounding fault there (cutting +1.67%
  to +1.6%) passes. Which reading a watch-list row shows comes from
  `content.py`; the verifier re-reads that reading and its threshold. A
  wrong formula in the dbt rollup itself is caught by the hand-checked unit
  tests, not by the verifier.
- The dbt project is found next to `src/`, so the package must be installed
  from this checkout (`pip install -e .`); a plain wheel install has no
  `dbt/` folder.
- The per-series ranges catch unit mistakes and broken downloads, not
  unusual readings; a real but extreme month inside the range passes.
- FRED series are revised after release. A deck reflects the data on the
  retrieval date in `data/extract/provenance.json`, not later revisions.
- The findings rules describe what moved; they do not forecast and do not
  explain causes.
- The cutoffs are fixed by hand. `supply-qbr study` shows what they do on
  34 quarters from 2018 (one pandemic included) but does not test them on
  the longer history in the raw downloads, and for freight it shows that
  a move at the 1 percent cutoff is not followed by another the same way
  more often than chance.
- The slide images are LibreOffice's drawing, not PowerPoint's. Calibri is
  replaced by Carlito, which has the same letter widths, so lines break in
  the same places, but chart styling can differ in detail. The images are
  checked for the right slide and the deck's hash, not compared pixel by
  pixel, since another LibreOffice version draws slightly different pixels.
- Text fit is an estimate (half the font size per character), not
  PowerPoint's own text layout with Calibri's real letter widths: a line of
  wide capitals could overflow and pass, and narrow text could fail early.

## What I learned

Each point names the file or test where it can be seen.

- **A native chart is XML plus a hidden workbook, and the XML can be read
  back.** `render.py` passes the numbers to python-pptx as
  `CategoryChartData`; the saved deck keeps them as the cached `<c:val>`
  points of each series in `ppt/charts/`, next to an embedded workbook in
  `ppt/embeddings/` that Edit Data opens
  (`test_chart_is_native_with_embedded_workbook`). `verify.py` reads the
  points back through python-pptx and compares them with DuckDB. python-pptx
  has no property for "which point is highlighted", so `accent_points` in
  `verify.py` looks for the accent colour inside the `<c:dPt>` elements of
  each series; colouring a second column in the accent colour is then caught
  (`test_demand_highlight_moved_is_caught`).
- **Reference lines belong in the chart data, not on top of it.** The
  pressure chart's +1.0 and -1.0 lines are two extra series filled from
  `THRESHOLDS` in `findings.py` and styled as dashed grey lines by
  `_style_threshold_series` in `render.py`. They show in Edit Data, move
  with the chart and are checked point by point: dragging the +1.0 line to
  +0.5 gives 12 errors (`test_moved_threshold_line_is_caught`).
- **A .pptx records the clock as well as the data.** Every zip entry and
  every embedded chart workbook carries the time it was written, so two
  builds a minute apart differ. `repro.py` pins those times to the data's
  retrieval date, and `test_without_normalizing_the_two_builds_differ` and
  `test_two_builds_of_the_same_quarter_have_the_same_sha256` in
  `tests/test_repro.py` show the before and after.
- **python-pptx can change a slide master but cannot add a shape to one.**
  `template.py` starts from python-pptx's default 4:3 template with eleven
  layouts, keeps only "Title Only" (renamed "QBR Content"), sets the
  headline style once in the master's `p:titleStyle`, and copies the "Public
  data, not company data" text box from a scratch slide into the master's
  shape tree with a new shape id. Because the label is on the master, no
  slide can lose it. `tests/test_template.py` checks the single 16:9 layout,
  that the label sits on the master and on no slide, and that shape ids are
  unique. The verifier reads the headline size back from the master
  (`master_title_size` in `verify.py`) to estimate whether text fits.
- **Why verify the saved file against the data.** A deck is edited by
  hand, copied forward and reopened weeks later; building it carefully
  says nothing about the file someone opens. `tests/test_render_verify.py`,
  `tests/test_watch.py` and `tests/test_method.py` hold 19 tests that edit a
  saved deck on purpose (a table cell, a chart point, a threshold line, a
  watch-list value, a licence, a pasted picture, a shape moved off the slide)
  and check that each edit is reported on the slide where it was made. The same pass found a real bug in the generated
  decks: with all four watch rules triggered the headline was 143 characters,
  three lines in a two-line box (`CHANGELOG.md`, #31). The verifier also has
  limits I only saw by using it: it reads its numbers from the same DuckDB
  tables the deck was built from, so the rollup formulas are checked separately against hand
  arithmetic from `data/extract/monthly.csv` (`tests/test_warehouse.py`,
  `tests/test_artifacts.py`), and it cannot see inside a chart's drawing,
  which is how the render by `scripts/render_slides.py` showed the pressure
  chart's quarter labels sitting on the zero line.
- **Percent change is meaningless for an index that crosses zero.**
  `change_text` in `content.py` shows percent for new orders and freight and
  points (current minus earlier) for the two ratios and the GSCPI. Two
  examples from the committed decks: in `artifacts/supply-qbr-2023Q2.pptx`
  the GSCPI went from -0.11 in Q1 2023 to -1.32, shown as -1.21 points;
  as a percent that is +1,065.5%, which reads as a large rise although
  pressure eased. In `artifacts/supply-qbr-2026Q3.pptx` it went from -0.03
  a year earlier to 1.18, shown as +1.21 points; as a percent that is
  -3,636.7%, a fall, although pressure rose. `tests/test_learned.py` redoes
  both by hand from `data/extract/monthly.csv`.

## Next steps

1. Build the Q4 2026 deck when its last months are published. On 2026-12-06
   three indicators stopped at September; `python scripts/fetch_data.py
   --check` (`refresh.py`) prints "2026Q4 can now be reported." once all
   five have October to December. Then refresh the extract, rebuild with
   `supply-qbr build-all` and rerun `scripts/render_slides.py`.
2. Move the pressure chart's quarter labels off the zero line by setting the
   category axis tick labels to the low position in `_chart` in
   `render.py`, and add a check to `verify.py` that reads that setting back.
3. Also compare the embedded workbook with the data. `verify.py` reads the
   cached `<c:val>` points; the workbook in `ppt/embeddings/` that Edit
   Data opens is only touched by `repro.py` to pin its dates.
4. Show near misses on the watch list. The rules in `findings.py` either
   trigger or not; in Q3 2026 freight fell 1.0% but only 0.9% the quarter
   before, so "freight down two quarters" did not trigger and the slide
   does not say how close it came (`test_freight_down_two_quarters_not_triggered_by_real_q3_2026_pattern`).
5. Replace the half-font-size width estimate in `layout.py` with Calibri's
   real letter widths, so a line of wide capitals cannot pass the fit check
   and then overflow in PowerPoint.
