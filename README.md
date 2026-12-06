# supply-qbr-decks

Builds a quarterly business review (QBR) PowerPoint deck about the US supply
chain from five public indicators, and then reopens the saved .pptx to check
every number on it against the data.

All data is public (US Census Bureau and Bureau of Transportation Statistics
series republished by FRED, and the New York Fed's Global Supply Chain
Pressure Index). The decks describe the US economy, not any company. They are
not any employer's work, data or results.

Status: foundation. The pipeline runs end to end for all seven planned
slides (executive summary, demand, inventory, freight, supply chain
pressure, risks and watch list, and method and sources). Remaining work is
listed in [docs/ROADMAP.md](docs/ROADMAP.md).

![Terminal output of building and verifying the Q3 2026 deck](docs/verify-output.svg)

*Real output of the two commands shown, captured by `python scripts/capture_terminal.py`.*

## Problem

Analysts are often asked each quarter for a short executive deck: what
happened to demand, inventory and freight, and how much pressure the supply
chain was under. These decks are usually rebuilt by hand. Charts get pasted
in as pictures, numbers drift away from the source, and the wording of the
story changes from quarter to quarter.

This project makes the deck a build output. Every number on a slide comes
from a SQL query over the downloaded data, every chart is a native editable
PowerPoint chart, every slide has speaker notes that say how the figures
were calculated, and a verifier fails the build if any figure on the slide
does not match the data.

## Approach

1. **Fetch** five monthly series, keep the raw downloads with SHA-256
   checksums, and write a small tidy extract (2018 onward) that is committed
   so everything runs offline. Sources, licences and the retrieval date are in
   [docs/DATA.md](docs/DATA.md).
2. **Roll up** to quarters in DuckDB SQL: quarter average, change on the
   previous quarter and on the same quarter a year earlier. A quarter with
   fewer than three months of data is refused, not reported.
3. **Findings**: rules with written thresholds turn the numbers into
   sentences, for example "rose/fell" only when new orders move by at least
   1 percent, otherwise "roughly flat". Four watch rules (stock building while
   orders fall, inventory ratio up two quarters, freight down two quarters,
   GSCPI above +1.0) fill the watch list with the readings that tripped them.
4. **Content, then rendering**: slide content (headline, table cells, chart
   series, notes, the list of figures each slide may show) is computed first,
   then drawn with python-pptx on one slide master.
5. **Verify**: the saved file is reopened. Text, every table cell and every
   chart point are compared with the data; chart points are read back from
   the chart XML and compared with the DuckDB quarter averages directly, and
   the GSCPI threshold lines are compared with the thresholds in
   `findings.py`. Each watch-list reading is read again from DuckDB by
   series, quarter and field and re-tested against its threshold. Each row
   of the method and sources table is rebuilt from `sources.py` and
   `data/extract/provenance.json` and compared cell by cell.

## Architecture

```mermaid
flowchart LR
    A[FRED CSV x4<br/>NY Fed GSCPI CSV] -->|scripts/fetch_data.py| B[data/raw/date<br/>+ manifest.json checksums]
    B -->|parse.py| C[data/extract/monthly.csv<br/>committed]
    C -->|warehouse.py<br/>sql/quarterly.sql| D[(DuckDB<br/>quarterly view)]
    D --> E[findings.py<br/>threshold rules]
    D --> F[content.py<br/>SlideContent]
    E --> F
    F --> G[render.py + template.py<br/>python-pptx, one master]
    G --> H[artifacts/*.pptx]
    H --> I[verify.py<br/>reopen and compare]
    D --> I
```

| Module | One job |
|---|---|
| `sources.py` | The five series: URL, publisher, unit, licence |
| `parse.py` | FRED and GSCPI CSV files to (series, month, value) rows |
| `fetch.py` | Download with checksums; write the trimmed extract and provenance |
| `provenance.py` | Read and validate `provenance.json` (dates, row count, checksums) |
| `warehouse.py`, `sql/quarterly.sql` | DuckDB quarterly rollup; refuses incomplete quarters |
| `fmt.py` | The only place numbers are rounded and formatted for slides |
| `findings.py` | Rules and thresholds that produce the sentences and the watch list |
| `content.py` | What each slide says and shows, as plain data |
| `template.py` | The 16:9 slide master, layout and fixed regions |
| `render.py` | Draws content as native charts, tables, text and notes |
| `verify.py` | Reopens a saved deck and checks it against the data |
| `cli.py` | `supply-qbr build` and `supply-qbr verify` |

## Results

Measured on the committed extract (data retrieved 2026-12-06), latest
complete quarter Q3 2026, on an Apple Silicon laptop (arm64), Python 3.12:

```
python benchmarks/bench.py --runs 10 --json benchmarks/results.json
```

| Measure | Value |
|---|---|
| Figures checked by the verifier | 167 of 167 match |
| Chart points read back from chart XML and matched | 84 (60 data, 24 threshold) |
| Slides on the single master's layout | 7 of 7 |
| Picture shapes (pasted charts) | 0 |
| Median time: load extract into DuckDB | 19.7 ms |
| Median time: compute slide content | 91.4 ms |
| Median time: write the .pptx | 38.2 ms |
| Median time: reopen and verify | 174.2 ms |
| Median total per deck | 325.5 ms |
| Deck size | 67,354 bytes |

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

## How to run

Requires Python 3.10 or newer.

```
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest -q                                   # 107 tests, offline
supply-qbr build --quarter latest           # writes artifacts/supply-qbr-<quarter>.pptx and verifies it
supply-qbr verify artifacts/supply-qbr-2026Q3.pptx
python scripts/fetch_data.py                # optional: download fresh data (needs internet)
python benchmarks/bench.py --runs 10
```

Open the .pptx in PowerPoint: the demand column chart and the inventory,
freight and pressure line charts are native charts (the pressure chart's
dashed +1.0 and -1.0 lines are two more series in the same sheet) (right-click, Edit Data opens the embedded
sheet) and the notes pane holds the calculation for every slide. How each indicator and calculation works is
explained in plain language in [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md).

## Limitations

- The watch rules are fixed at four and the 'two quarters' rules look only
  at the last two quarters; a rule that just missed its threshold is not
  shown.
- Rebuilding the same quarter gives the same slide text, tables and chart
  values, but the .pptx bytes differ because the zip entries carry the build
  time. Byte-identical rebuilds are planned.
- The verifier checks the deck against slide content computed by the same
  code, plus chart points straight from DuckDB. A wrong formula in the
  rollup itself is caught by the hand-checked unit tests, not by the verifier.
- FRED series are revised after release. A deck reflects the data on the
  retrieval date in `data/extract/provenance.json`, not later revisions.
- The findings rules describe what moved; they do not forecast and do not
  explain causes.
- The rendering has been checked by reopening with python-pptx, not yet by a
  screenshot of PowerPoint or LibreOffice output.
