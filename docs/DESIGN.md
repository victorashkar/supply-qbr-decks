# Design: supply-qbr-decks

## Problem
Operations, supply chain and business analysts are asked each quarter for a short executive deck: what happened to demand, inventory and freight, how much pressure the supply chain was under, and what to watch next. Such decks are usually rebuilt by hand. Charts get pasted as pictures, numbers drift from the source, and the story changes each quarter. This project builds the quarterly business review deck from public US supply-chain indicators, so every number on a slide comes from a query. Each deck uses one slide master, native editable PowerPoint charts and tables, and speaker notes that state the finding and how each figure was computed. A test suite reopens the saved .pptx files and checks every chart series and table cell against the data, and every number in the text against the values the data gives for that slide. Committed example decks cover several past quarters and the latest full quarter. The decks describe public US indicators. They are not any company's data or results.

Target roles: Business analyst, data analyst, operations analyst, supply chain analyst, inventory or demand planning analyst, project or program coordinator, business intelligence analyst (entry level)

## Data (real, public)
- FRED: Total Business Inventories to Sales Ratio (ISRATIO, US Census Bureau): https://fred.stlouisfed.org/graph/fredgraph.csv?id=ISRATIO (US Census Bureau data republished by FRED; public domain, cite source and FRED)
- FRED: Manufacturers' New Orders, Total Manufacturing (AMTMNO, US Census Bureau): https://fred.stlouisfed.org/graph/fredgraph.csv?id=AMTMNO (US Census Bureau data republished by FRED; public domain, cite source and FRED)
- FRED: Retailers Inventories to Sales Ratio (RETAILIRSA, US Census Bureau): https://fred.stlouisfed.org/graph/fredgraph.csv?id=RETAILIRSA (US Census Bureau data republished by FRED; public domain, cite source and FRED)
- FRED: Transportation Services Index, Freight (TSIFRGHT, US Bureau of Transportation Statistics): https://fred.stlouisfed.org/graph/fredgraph.csv?id=TSIFRGHT (US BTS data republished by FRED; public domain, cite source and FRED)
- New York Fed Global Supply Chain Pressure Index (GSCPI) data: https://www.newyorkfed.org/medialibrary/research/interactives/data/gscpi/gscpi_interactive_data.csv (New York Fed, free to use with attribution under its terms of use)

Change from the first draft (2026-12-06): the workbook link first listed here (.../interactive/gscpi/downloads/gscpi_data.xlsx) now redirects to a 404 page. The working workbook link (.../interactives/gscpi/downloads/gscpi_data.xlsx) serves a legacy binary .xls file, which openpyxl cannot read. The New York Fed's interactive page loads the same index from the CSV above, which has one column per monthly release (vintage). The fetch script reads the newest vintage column from that CSV, so openpyxl is not needed for this source.

Project type: analysis-report

## Architecture
data-pipeline; UI: static-published-report; stack: Python, python-pptx (native charts, tables, slide master, notes), DuckDB SQL, dbt (dbt-duckdb, with schema tests), pandas, pytest, Docker, GitHub Actions

## Modules
- fetch: downloads the five public series into a dated raw folder with a checksum manifest, so a run can be repeated offline
- dbt models on DuckDB: monthly staging, quarterly rollups (quarter average, quarter-over-quarter and year-over-year change) and tests for not-null, unique quarter and accepted ranges
- findings: rules that turn the numbers into plain sentences with thresholds that are written down, such as inventory ratio rising for two quarters while new orders fall
- template: one built slide master with fixed title, takeaway headline, chart, table, source footer and a 'public data, not company data' label
- deck builder: takes a quarter and writes a 7-slide .pptx (summary, demand, inventory, freight, pressure, risks and watch list, method and sources) with native charts and tables plus speaker notes
- verify: reopens the saved deck and compares every chart series and table cell with the DuckDB result, and checks each number in the text is one of the DuckDB values for the slide's series
- docs/HOW_IT_WORKS.md: a business-student explanation of each indicator, each calculation and each slide
- artifacts/: committed example decks for several quarters

## Results to measure
- Number of figures on each slide that are checked against the data: target 100 percent, reported per deck
- Chart series points matched to the query result per deck
- Slides that use the slide master layouts: 7 of 7, and 0 chart pictures
- Rebuilding the same quarter from the same raw files produces identical slide text and chart values, and an identical file (same SHA-256)
- Time to produce a new quarter's deck from a fresh checkout, in seconds
- Count of dbt tests passed on the quarterly models

## Tests
- Every number in slide text is parsed and must be one of the DuckDB values for the slide's series, to its stated rounding (a set check: it does not prove which sentence the number belongs in)
- Chart XML series values equal the quarterly table for each chart
- Table cells on each slide equal the query result
- Every slide has non-empty speaker notes that name the series and the calculation
- All slides use layouts from the single master and contain no picture shapes
- Hand-computed quarter average and change for two quarters from a small fixed CSV fixture
- The quarter rollup refuses an incomplete quarter with fewer than three months
- The findings rules give the expected sentence on fixture data built to trigger each rule
- dbt schema tests pass on the quarterly models

## Demo
A screenshot of the summary slide and the inventory slide of the latest full quarter's deck opened in PowerPoint. The inventory slide has a takeaway headline, a native line chart of the inventories-to-sales ratio with the quarter highlighted, a quarter-over-quarter table and a source footer. Next to it is the speaker notes pane and the terminal showing 'verify: 214 of 214 figures match'. A second screenshot shows the chart's 'Edit Data' sheet to prove the chart is native.
