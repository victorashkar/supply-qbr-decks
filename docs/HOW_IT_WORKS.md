# How it works

This page explains the project for someone who knows business but not
programming. Every claim here is something the code does and the tests check.
[WORKED_EXAMPLE.md](WORKED_EXAMPLE.md) follows the same method with real
numbers for one slide, so each figure can be checked with a calculator.

## The question the deck answers

"Last quarter, did demand grow, are companies holding more or less stock
than they need, is freight moving, and how stressed are global supply
chains?" These are the four things a supply chain or operations leader asks
at a quarterly business review.

## The whole path, step by step

One command, `supply-qbr build --quarter latest`, runs steps 2 to 6. Each
step hands the next one a file or a table, so any step can be checked on
its own.

1. **Download (only when refreshing).** `scripts/fetch_data.py` downloads
   the five series, keeps the original files with a fingerprint (SHA-256
   checksum) of each, and writes the small monthly table that is committed,
   `data/extract/monthly.csv`, with a record of when and where it came from,
   `data/extract/provenance.json`. Everything after this works offline.
2. **Turn months into quarters (dbt).** Three SQL files run in order and
   write one database file, `build/warehouse.duckdb`:
   - `stg_monthly` reads the monthly table as it is, one row per indicator
     and month;
   - `quarterly` averages each quarter and works out the change on the
     previous quarter and on the same quarter a year earlier, for complete
     quarters only;
   - `quarter_coverage` counts how many months each quarter has, so the tool
     can say "Q4 has only 2 of 3 months" instead of reporting half a quarter.

   Then 26 tests run on those tables (described below). If one fails, no
   deck is made.
3. **Read 12 quarters per indicator and apply the rules.** The deck builder
   reads each indicator's last 12 quarters from the database and the
   threshold rules (`findings.py`) turn them into sentences and the watch
   list.
4. **Decide what each slide says.** Seven slide builders, one per slide,
   each produce the slide's headline, table, chart numbers, notes and the
   list of numbers the slide is allowed to show: `summary_slide`,
   `demand_slide`, `inventory_slide`, `freight_slide`, `pressure_slide`,
   `watch_slide` and `method_slide` (the last one from the download record,
   not the database).
5. **Draw the deck.** The content is drawn on the one slide master as
   native PowerPoint charts and tables, and the saved file has its internal
   dates pinned so the same data always gives the same file.
6. **Check the saved deck.** The file is opened again. Every chart point
   and every number in the indicator tables is worked out again from the
   database; every number in the text must be one of the true values for
   that slide (the next section says what that does and does not prove);
   the watch list and sources table are checked against the database, the
   rules and the download record; and every
   box is checked to sit on the slide and hold its text. The result is one
   line, "verify: 167 of 167 figures match" for the latest deck. With
   `supply-qbr verify DECK --json report.json` the same check also writes a
   report file with the counts for each slide and any mismatch; its layout
   is described in `docs/verify-report.schema.json`.

Steps 2 to 6 run inside a Docker container (see "One command on a new
computer" below), which needs nothing installed except Docker. The README's
Architecture section draws this path as a diagram and lists every file.

## The five indicators

| Indicator | Plain meaning | Unit | Why it matters |
|---|---|---|---|
| Manufacturers' new orders (AMTMNO) | Dollar value of new orders US factories received in a month | Millions of dollars, seasonally adjusted | Demand signal: orders today become production and shipments later |
| Total business inventories to sales ratio (ISRATIO) | How many months of sales businesses hold as stock | Months of sales | Lean or heavy stock. 1.35 means stock equals 1.35 months of sales |
| Retail inventories to sales ratio (RETAILIRSA) | The same ratio for retailers only | Months of sales | Retail is closest to the consumer, so it shows over- or under-stocking first |
| Freight Transportation Services Index (TSIFRGHT) | Volume of freight moved by truck, rail, pipeline, water and air | Index, year 2000 = 100 | Physical activity: are goods actually moving |
| Global Supply Chain Pressure Index (GSCPI) | New York Fed index combining shipping costs and delivery delays worldwide | Standard deviations from its long-run average | 0 is a normal level; above 1 is unusually high pressure |

"Seasonally adjusted" means the publisher has removed the normal calendar
pattern (for example, the pre-holiday rise), so one month can be compared
with the previous month.

## The calculations

All calculations are in one SQL file, `dbt/models/marts/quarterly.sql`. It
is part of a small dbt project (dbt is a tool that runs SQL files in order
and tests their results). `dbt build` reads the monthly extract into a
staging table, builds the quarterly table from it into one DuckDB database
file, and runs the checks described under "Checks on the data before any
slide is drawn" below. The deck builder only reads that file.

1. **Quarter average.** Each indicator is published monthly. A quarter's
   value is the simple average of its three months. Example: if the ratio is
   1.30, 1.32 and 1.34 in January to March, Q1 is (1.30 + 1.32 + 1.34) / 3 =
   1.32.
2. **Only complete quarters.** If a quarter has only one or two months
   released so far, it is refused. Reporting a half quarter as if it were a
   full one would mislead. The charts need the last 12 quarters of each
   indicator. The tool asks the database for all 12 at once, then checks
   that none is missing; if one is (for example a quarter in the middle
   with no data), the deck is refused and the error names that quarter.
3. **Quarter-over-quarter (QoQ) change.** This quarter minus the previous
   quarter. Example: Q2 = 1.38 and Q1 = 1.32 gives +0.06.
4. **Year-over-year (YoY) change.** This quarter minus the same quarter a
   year earlier. This removes any leftover seasonal effect.
5. **Percent or points?** For dollar amounts and the freight index the deck
   shows percent change ((new - old) / old). For the two ratios and the GSCPI
   it shows the change in points (new - old). The GSCPI can be negative or
   cross zero, and a percent change of a number near zero is meaningless.
   From Q3 2025 (-0.03) to Q3 2026 (1.18) pressure rose by 1.21 points, but
   as a percent that is -3,636.7%, a "fall". From Q1 2023 (-0.11) to Q2 2023
   (-1.32) pressure eased by 1.21 points, but as a percent that is +1,065.5%,
   a "rise". The README's "What I learned" section and
   `tests/test_gscpi_points.py` work both out from the monthly numbers.

These steps are checked by hand-worked examples in `tests/test_warehouse.py`
(run against the database dbt builds)
and `tests/test_content.py`, using small synthetic numbers that are
labelled as synthetic.

## Checks on the data before any slide is drawn

dbt runs 26 tests, listed in `dbt/models/schema.yml`. A deck is only built
if all of them pass. In plain words they check:

- **No blanks.** Every row has an indicator code, a month and a value, and
  every quarter has an average.
- **No double counting.** Each indicator has at most one value per month,
  and at most one row per quarter. A month loaded twice would otherwise
  weigh twice in the average.
- **Only known indicators.** The code must be one of the five above.
- **Values in a sensible range for that indicator.** Each indicator has its
  own unit, so each has its own range: new orders $200bn to $1,000bn a month
  (written in $ millions), the inventories-to-sales ratio 1.0 to 2.0 months,
  the retail ratio 0.8 to 2.0 months, the freight index 50 to 250, and the
  GSCPI -5 to +5 standard deviations. The ranges are wide on purpose: the
  2018-2026 data runs from $362bn to $685bn, 1.26 to 1.74, 1.10 to 1.68,
  123.7 to 140.6 and -1.56 to 4.43. They catch a wrong unit (new orders
  typed in billions instead of millions) or a broken download, not an
  unusual quarter.
- **Three months behind every quarter.** A custom test counts the months
  behind each reported quarter and fails unless it is exactly three. The
  tests prove this works by loosening the rollup on purpose so it keeps a
  one-month quarter, and checking that this test then fails.

## Is there new data to report?

The publishers release one month at a time, weeks after the month ends, and
often correct (revise) months they already released. Before rebuilding, an
analyst runs `python scripts/fetch_data.py --check`. It downloads the five
files again and compares them, month by month, with the numbers the decks
were built from. It answers three questions:

1. **Which months are new?** For example, the freight index's latest month
   moving from September to October.
2. **Which old numbers changed?** Each changed month is shown with its old
   and new value. A revision matters because a deck already sent out showed
   the old figure; if a quarter's average moves, the next deck will show a
   different number for that same quarter, and someone will ask why.
3. **Is a new quarter complete?** A quarter can only be reported once all
   three of its months exist for all five indicators. The slowest indicator
   decides: on 2026-12-06 new orders already had October, but three
   indicators stopped at September, so the newest reportable quarter was
   Q3 2026. When the last missing month arrives the check says, for
   example, "2026Q4 can now be reported".

The check only reports. It does not change the stored data, so the
committed decks stay tied to the download they were built from until
someone decides to refresh.

## How the sentences are written

`src/supply_qbr/findings.py` holds a few rules with thresholds written down
in one place:

- New orders and freight "rose" or "fell" only if they moved at least
  **1 percent** on the previous quarter. Smaller moves are "roughly flat".
- The inventories-to-sales ratio "rose" or "fell" only if it moved at least
  **0.01** months of sales; otherwise it "held at about" its level. Two
  moves in the same direction in a row are called out ("fell for a second
  quarter in a row").
- GSCPI above **+1.0** is "well above its long-run average", below **-1.0**
  "well below", otherwise "within one standard deviation".
- A warning ("stock is building as orders fall") is added when the ratio
  rose for two quarters while new orders fell by 1 percent or more.

The summary slide's headline joins short versions of the orders, inventory
and pressure findings, for example: "Q3 2026: new orders up 1.2%, inventory
ratio flat at 1.35, supply chain pressure high at 1.18".

### Why these cutoffs? The threshold study

A cutoff decides when a change is big enough to talk about. Set it too
low and every wobble becomes a "rise"; set it too high and the deck says
"flat" while things move. `supply-qbr study` looks at all 34 quarters in
the extract that have a previous quarter and writes
[threshold-study.md](threshold-study.md). It asks three plain questions.

1. **How big is a normal quarter's move?** Sort the 34 changes by size,
   ignoring the sign, and read off the middle one (the median) and the
   one a quarter of the way up (the 25th percentile). For new orders the
   1 percent cutoff sits near the 25th percentile (0.95%), so roughly the
   quietest quarter in four is called flat. For freight it sits at the
   median (0.99%), so half the quarters are flat.
2. **Is the cutoff finer than the data?** The inventories-to-sales ratio
   is published with two decimals (1.35, 1.36). A quarter average of three
   such months can only move in steps of 0.01 / 3, about 0.0033. A 0.01
   cutoff needs three of those steps, so a single month ticking up by 0.01
   is not called a rise.
3. **Does a move tend to continue?** For each quarter that moved, look at
   the next quarter: did it move the same way? Compare that with chance,
   meaning what you would expect if each quarter's direction were picked
   at random with the same number of ups, flats and downs. For example, at
   1 percent new orders were up 17 times, flat 9 and down 8 in 34
   quarters; chance gives (17 x 17 + 8 x 8) / (34 x 25) = 42%. The data
   gives 15 of 24, or 62%, so a new orders move is a fair hint about the
   next quarter. Freight gives 3 of 15 (20%) against 24% by chance: a
   freight move says nothing about the next one, which is why "freight
   down two quarters" fired only in early 2020.

It also reruns the four watch rules on every quarter with all the cutoffs
halved and doubled, so you can see how touchy each rule is (stock building
as orders fall fires 6, 4 and 1 times). The GSCPI band is different: the
New York Fed already scales the index so 1.0 is one standard deviation of
its history since 1997, but 2018 to 2026 was an unusual stretch, and 13 of
the 35 quarters in the extract are above +1.0.

The study describes the cutoffs; it does not change them, and 34 quarters
with a pandemic in them is a small sample.

## The slides

Every slide uses the same slide master (16:9, one layout called
"QBR Content"): a small section label, a takeaway headline, the chart and/or
table, a source line at the bottom, and the label "Public data, not company
data", which sits on the master itself so it is on every slide.

1. **Executive summary.** Headline, a table of all five indicators (quarter
   value, change on the previous quarter, change on a year earlier) and the
   findings as bullets.
2. **Demand.** Manufacturers' new orders for the last 12 quarters as a
   native column chart, one column per quarter, each the average month in
   billions of dollars (the source is in millions, so the chart divides by
   1,000). The reported quarter's column is in the accent colour and the
   axis starts at zero, because a column's length is read as its size. The
   headline is the orders finding (rose, fell or roughly flat, using the 1
   percent threshold). A small table shows the previous and current quarter
   with the percent change on the quarter (QoQ) and on the year (YoY), and a
   bullet gives the level a year earlier.
3. **Inventory.** The two inventories-to-sales ratios for the last 12
   quarters as a native line chart, with the reported quarter marked in the
   accent colour; a table of the previous and current quarter with QoQ and
   YoY change; and a reminder of what the ratio means.
4. **Freight.** The freight Transportation Services Index for the last 12
   quarters as a native line chart, with the reported quarter marked in the
   accent colour. The index counts the volume of goods carried by for-hire
   trucks, trains, pipelines, barges and planes, set to 100 in the year 2000.
   It answers a different question from new orders: orders say what was
   bought, freight says whether goods are physically moving. The headline is
   the freight finding with the same 1 percent threshold as new orders; for
   example a drop from 136.8 to 135.3 is about -1.05%, so the deck says
   "fell 1.0%". A small table shows the previous and current quarter with
   QoQ and YoY percent change, and a bullet gives the level a year earlier.
   A line is used here instead of columns because an index level is not an
   amount whose length from zero means anything; the change is what matters.

5. **Supply chain pressure.** The New York Fed's GSCPI for the last 12
   quarters as a native line chart, with the reported quarter marked in the
   accent colour and two dashed lines at **+1.0** and **-1.0**. The index is
   measured in *standard deviations*. A standard deviation is the typical
   size of a swing away from the average. The New York Fed scales the index
   so its long-run average is 0 and one typical swing is 1, so a reading of
   +1.18 means pressure was about 1.2 typical swings above normal. If
   readings followed a bell curve, about two thirds of them would sit
   between -1 and +1, so a quarter outside the dashed lines is unusual. The
   dashed lines are not drawn shapes: each is a chart series whose 12 values
   are all +1.0 (or all -1.0), taken from the same thresholds the findings
   rule uses, so they move with the data in Edit Data and the verifier can
   check them. The headline is the pressure finding ("well above", "well
   below" or "within one standard deviation"; exactly +1.0 counts as
   within). The table shows the previous and current quarter and the change
   in points, not percent, because the index crosses zero. A bullet counts
   how many of the 12 quarters were above +1.0 and below -1.0. In the Q3
   2026 deck the index averaged 1.18, down from 1.60 in Q2 2026, and 2 of
   the 12 quarters were above +1.0.

6. **Risks and watch list.** "What should we watch next quarter?" Four
   rules, written down in `findings.py`, are checked every quarter:

   | Rule | Triggers when | Why watch it |
   |---|---|---|
   | Stock building as orders fall | The inventories-to-sales ratio rose by 0.01 or more in each of the last two quarters **and** new orders fell 1% or more this quarter | Stock is piling up while demand weakens: a sign of discounting or production cuts ahead |
   | Inventory ratio up two quarters | The ratio rose by 0.01 or more in each of the last two quarters | Two rises in a row is a trend, not noise |
   | Freight down two quarters | The freight index fell 1% or more in each of the last two quarters | Fewer goods moving for half a year |
   | Supply chain pressure high | The GSCPI quarter average is above +1.0 | Delivery delays and shipping costs are unusually high |

   The table on the slide has one row per number that tripped a rule: which
   reading, which quarter, its value and the threshold it crossed, so anyone
   can check "why is this on the list?". The first rule always comes with
   the second (it is the second plus falling orders), so both are listed.
   If no rule triggers, the slide says "No rule triggered" and shows no
   table. Exactly on a threshold counts for the 'or more'/'or lower' rules
   (a -1.0% fall counts) but not for the GSCPI rule (exactly +1.0 is not
   above +1.0). In the Q3 2026 deck 1 of 4 rules triggered: supply chain
   pressure (1.18). Freight fell 1.0% in Q3 2026 but only 0.9% in Q2 2026,
   so "freight down two quarters" did not trigger.

7. **Method and sources.** "Where did every number come from?" A
   full-width table has one row per indicator: its code (for example
   AMTMNO), who publishes it, its unit, the licence it is used under, the
   date it was downloaded and its vintage. A *vintage* is which edition of
   the numbers was used. Statistics agencies revise past months as better
   information arrives, so the same month can have different values in
   different editions. FRED always serves its latest edition, so for the
   four FRED series the vintage is "Latest at retrieval". The New York Fed
   file keeps every monthly edition of the GSCPI side by side; the deck uses
   the newest one, dated 2026-12-01 in the committed data. Below the table
   are the calculation steps in plain words: download and checksum the
   files, keep months from 2018-01-01 (528 rows), average three months into
   a quarter, measure change in percent or points, write the sentences from
   threshold rules and round once. The speaker notes add each download's web
   address, size and checksum, so anyone can download a file again and see
   whether it is the same. The table is not typed in: the code, publisher,
   unit and licence come from `sources.py`, and the dates come from
   `data/extract/provenance.json`, the record the download script wrote.

Each slide's speaker notes repeat the finding, name each series by its code
and source, and say how it was calculated, so a presenter can answer "where
does this number come from?".

## Why the numbers can be trusted

After the deck is saved, `supply-qbr verify` opens the file again, as
PowerPoint would, and checks:

- every number in the headline, bullets and source line is one the slide is
  supposed to show, and every expected number is there;
- each of those numbers is also worked out again from the data, without the
  code that wrote the slide: it must be the quarter's value, the previous
  quarter's, the value a year earlier, or the change between them, for an
  indicator on that slide (or a threshold, a count of quarters, or a date
  from the download record). This proves the number is true, though not
  that it sits in the right sentence; the wording itself is compared with
  what the slide builder produced;
- every number in the five indicator tables is worked out again from the
  database: the row says which indicator, the column says which quarter or
  which change, and the change is recalculated from the two quarter
  averages. A table cell that the slide builder got wrong fails here even
  though the deck shows exactly what the builder produced;
- every point in every chart, read back out of the chart's own XML, equals
  the quarter average from the database (for new orders, divided by 1,000
  to get billions);
- each chart is the expected kind (column or line) and only the reported
  quarter is drawn in the accent colour;
- every point of the pressure chart's two threshold lines equals the +1.0
  and -1.0 thresholds written in `findings.py`;
- every reading in the watch list is looked up again in the database by
  indicator, quarter and measure, must equal the number in the table, and
  must still cross its threshold;
- every row of the method and sources table is rebuilt from `sources.py`
  and `provenance.json` and must equal the slide cell by cell; the web
  address recorded for each download must be the one `sources.py` names,
  and the dates and row count in the steps must be the ones recorded;
- every slide uses the master's layout, has no pasted pictures, and has
  speaker notes naming its series.

Why check twice? The slide builders and the drawing step share the same
content, so comparing the deck only with that content would prove the file
was saved correctly, not that the numbers are right. A mistake in a builder
(say, the year-on-year change put in the quarter-on-quarter column) would
show up on the slide and in the content alike and still "match". The second
check, from the database, is what catches that kind of mistake.

The code keeps the two sides apart on purpose. The "what the data says"
side lives in its own file (`src/supply_qbr/verify/truth.py`), which only
reads the database, the thresholds and the download record and is not
allowed to open the deck at all; a test fails if it ever imports the
PowerPoint library. Reading the saved file, comparing the two, and adding
up the score are each in separate files next to it. That way the answer key
cannot be copied from the exam it is marking.

The tests make such mistakes on purpose, inside the slide builders rather
than in the saved file (`tests/test_verify_tamper.py`): the builders are
handed data with the quarter-on-quarter and year-on-year columns swapped,
with new orders $10bn too high, or with the all-business ratio in place of
the retail one, or they label the two ratio rows the wrong way round. Each
time the deck agrees with what the builder produced, and each time verify
still fails, naming the cells, chart points and text numbers that are
wrong.

Two gaps remain, and tests pin both so this page stays true. First, a
number in a sentence is only checked to be a true number for that slide,
not the right one for that sentence: with the columns swapped, the
headline "new orders rose 7.0% on the previous quarter" passes the text
check, because 7.0% is the true change on a year earlier. That deck fails
only because its tables show the same swap. Second, both the builders and
the checker round through the same formatting code (`fmt.py`), so a
rounding mistake there would be on both sides and would not be seen.

If someone edits a number by hand in PowerPoint, the verify step reports
exactly which slide and cell no longer match. The tests do this on purpose
(edit a table cell, change a chart point or a demand column, redraw the
column chart as a line, colour a second column, move or delete a threshold
line, change a watch-list value or threshold, change a vintage or licence on the
sources table, check an old deck against a newer download, type a number into a headline,
paste a picture) and check that each edit is caught.

The verifier counts what it checked. A "figure" is one number in the slide
text, one number in a table cell, or one point on a chart, and each slide
gets three counts plus how many of them matched. For the Q3 2026 deck the
inventory slide, for example, has 3 numbers in its text, 8 table cells and
24 chart points (two lines of 12 quarters), so 35 figures. Adding up the
seven slides gives 167 for the deck. `supply-qbr verify DECK --json
report.json` writes these counts, the share matched as a percent and any
errors to a file, slide by slide, so they can be read by another program or
kept as a record; the layout of that file is described in
`docs/verify-report.schema.json`. Every push runs this for the four example
decks and keeps the four reports with the CI run.

The small "CI" badge at the top of the README is a live traffic light
for this. GitHub draws it from the most recent run of
`.github/workflows/ci.yml` on the main branch: green ("passing") means the
tests, the dbt checks, the verification of all four example decks, the
Docker run and the slide pictures all succeeded on the latest merged
change; red ("failing") means at least one of them did not. Clicking it
opens the list of those runs.

## Will the words fit on the slide?

A correct number can still make a bad slide. PowerPoint does not complain
when a headline is too long for its box: the text simply runs out of the
box and over the chart below it. Because the headlines are written by rules,
a quarter where several things happen at once produces a longer sentence,
so the verifier also checks the layout of every slide:

- every box (headline, section label, chart, table, text, source line, and
  the "public data" label on the master) lies fully on the 13.33 x 7.5 inch
  slide;
- no two boxes overlap. A table is measured at the height it will grow to
  once long cells wrap onto a second line, since PowerPoint makes the row
  taller rather than cutting the text off;
- the text in each box fits it at its font size.

"Fits" is estimated with arithmetic anyone can redo, not by drawing the
slide. One character is counted as half the font size wide, one line as
1.2 times the font size tall, and the box loses 0.1 inch of margin on the
left and right and 0.05 inch at the top and bottom. The headline box is
12.33 inches wide and 1.0 inch tall and the headline is 26 point, so:

- usable width 12.13 inches = 873 points, one character 13 points, so 67
  characters per line;
- usable height 0.9 inch = 64.8 points, one line 31.2 points, so 2 lines;
- a character budget of 2 x 67 = 134 characters, a little less in practice
  because words are not split at the end of a line.

The longest headline in the four example decks is 130 characters (the
pressure slide of Q3 2025), so it fits. The check found one real problem:
when all four watch rules trigger, the watch-list headline that named each
rule was 143 characters long, three lines in a two-line box. That headline
now gives the count instead ("4 of 4 watch rules triggered") whenever the
names would not fit; the table below it still names every rule. A test
builds a deck with a deliberately long headline and checks that verify
fails on that slide while every figure still matches.

The estimate is an approximation of Calibri, not PowerPoint's own text
layout: a line of wide capital letters could need more room than it allows,
and a line of narrow letters less.

## Same data in, same file out

Building the same quarter twice from the same downloaded data gives exactly
the same file, down to the last byte. That matters because it turns "did
anything change?" into a yes-or-no question: compare the files' SHA-256
fingerprints (a 64-character code computed from every byte). If the
fingerprints match, nothing changed; if they differ, something in the
content did.

A .pptx file is a zip folder of XML files. Out of the box, each file in the
zip is stamped with the time the deck was saved, and each chart's
built-in Excel sheet records when it was created, so two builds a minute
apart would differ even with identical slides. After saving, `repro.py`
re-packs the zip with every one of those times set to the date the data was
downloaded (2026-12-06 for the committed extract) and keeps the files in the
same order. Nothing you can see in PowerPoint changes. A test builds the
same deck twice on clocks three days apart and checks the two fingerprints
are equal, and the benchmark reports how many different fingerprints its
runs produced (one).

## One command on a new computer

Normally the tool needs Python and a dozen libraries installed in the right
versions. The `Dockerfile` is a recipe for a sealed box (a container image)
that already holds Python, the exact library versions, the code, the SQL
models and the committed data. Someone with only Docker installed types:

```
docker build -t supply-qbr .
docker run --rm -v "$PWD/out:/out" supply-qbr
```

The first line packs the box; the second opens it, runs the data checks
(26 of 26 passed), builds the latest deck into the `out` folder and checks
it (167 of 167 figures match). Because the library versions in the box are
the same ones the committed decks were made with, the deck that comes out
is the same file, byte for byte, as `artifacts/supply-qbr-2026Q3.pptx`.
Every change to the project is also run this way on GitHub's machines.

## Four quarters, one format

`artifacts/` holds four example decks, written by one command:

```
supply-qbr build-all --quarters 2021Q4,2023Q2,2025Q3,latest
```

It runs the data checks once, works out all four decks, and only then saves
them, so a quarter that cannot be reported (for example one too early to
have 12 quarters of chart history) stops the run before any file is
written. Each deck is then checked as described above.

The quarters were picked because the data tells a different story in each.
The rules and the layout are the same; only the numbers change, and the
words follow from the numbers:

| Deck | What the data shows | Headline |
|---|---|---|
| Q4 2021 | Highest supply chain pressure in the extract: GSCPI 4.23 | new orders up 4.4%, inventory ratio flat at 1.29, supply chain pressure high at 4.23 |
| Q2 2023 | Stock building: inventory ratio 1.41, 1.42, 1.44 over three quarters | new orders flat, inventory ratio up again to 1.44, supply chain pressure low at -1.32 |
| Q3 2025 | Orders fell 1.1% and no watch rule tripped | new orders down 1.1%, inventory ratio down to 1.42, supply chain pressure near normal at -0.03 |
| Q3 2026 | Latest complete quarter; pressure back above +1.0 | new orders up 1.2%, inventory ratio flat at 1.35, supply chain pressure high at 1.18 |

The watch list differs too: pressure high in Q4 2021 and Q3 2026, inventory
ratio up two quarters in Q2 2023, and nothing in Q3 2025. The Q2 2023 rise
in Q1 2023 is exactly 0.01, the threshold itself; the rule says "+0.01 or
more", so it counts.

The same four quarters side by side, with the level and both changes for
every indicator, are in [quarter-comparison.md](quarter-comparison.md) and
at the top of the README. That table is not typed in: `supply-qbr compare`
works it out from the data with the same rounding and the same watch rules
as the slides, and a test fails if the committed copy or the README differs
from what the command gives. Read across a row and the story is plain:
pressure went from 4.23 (Q4 2021) to -1.32 (Q2 2023) to about zero (Q3
2025) and back to 1.18 (Q3 2026), while the all-business inventory ratio
peaked at 1.44 in the stock-building quarter.

`tests/test_artifacts.py` checks each headline against figures worked out
by hand from the monthly file (for example Q4 2021 pressure is
(3.923 + 4.347 + 4.426) / 3 = 4.23), checks that all four decks have the
same seven slides in the same order on the same layout, rebuilds all four
and compares them with the committed files.

## Pictures of the slides

The README shows pictures of the real slides, not mock-ups. They are made
from the committed Q3 2026 deck by a program rather than by hand:

1. LibreOffice, a free office suite that can open PowerPoint files, is run
   without a window and asked to save the deck as a PDF. Each slide becomes
   one PDF page.
2. A second tool, `pdftoppm`, turns each page into a picture (PNG) 1,600
   pixels wide.
3. The program reads the small orange label at the top of each slide
   ("EXECUTIVE SUMMARY", "INVENTORY") to pick which pictures to keep, so it
   still picks the right ones if the slide order ever changes.
4. All seven pictures are joined into an animated GIF that shows each slide
   for three seconds.

It also writes down a fingerprint (SHA-256) of the deck it drew. A test
compares that fingerprint with the deck in `artifacts/`; if the deck is
rebuilt with different numbers and the pictures are not redrawn, the
fingerprints differ and the test fails.

PowerPoint's own font, Calibri, cannot be installed freely on Linux, so
LibreOffice uses Carlito, a free font made to have exactly the same letter
widths. Words wrap at the same places, so the pictures show where each line
breaks as it would in PowerPoint, even if the letters look slightly
different.

Looking at the pictures found something the number checks cannot: on the
supply chain pressure slide, the quarter names along the bottom of the
chart sit on the zero line, in the middle of the chart, because the index
goes below zero. They are still readable but cross the line where it dips
below zero.

## What "version 1.0.0" means

Software projects number their releases so a reader knows which version
they are looking at. This project used 0.1.0 while the deck was being
built slide by slide. Version 1.0.0 (2026-12-06) marks the point where the
deck has all seven slides, the quarterly numbers come from the dbt project
with its 26 data checks, and the four example decks pass the checker:
671 of 671 checked figures match. Those are 336 chart points (240 compared
with the database, 96 on the threshold lines compared with the written
thresholds), 172 table cells (140 in the indicator tables rebuilt from the
database, 8 in the watch list read again from it, 24 in the sources table
rebuilt from the download record) and 163 numbers in slide text, each one
of the true values for its slide.

Before the version number changed, all four decks were rebuilt from the
committed data and compared with the ones in `artifacts/`; each came out
the same file, byte for byte. The release notes in
`docs/releases/v1.0.0.md` record each deck's fingerprint (SHA-256), and a
test recomputes those fingerprints and reruns the checker, so the notes
cannot quietly disagree with the decks. `CHANGELOG.md` lists, under 1.0.0,
every change that went into the release.

