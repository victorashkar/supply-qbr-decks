# Worked example: checking one slide by hand

This page takes one slide of the committed deck
`artifacts/supply-qbr-2026Q3.pptx`, the inventory slide (slide 3), and works
out every figure on it from the monthly data with a pencil or a calculator.
It then does the same for one percent change on the demand slide, and shows
what the verifier prints when a cell on the slide is changed by hand.

You need two files from this repository and nothing else:

- `data/extract/monthly.csv`, the monthly numbers as downloaded (one row per
  indicator and month: `series_id,month,value`);
- the deck itself, opened in PowerPoint or any program that reads .pptx.

[HOW_IT_WORKS.md](HOW_IT_WORKS.md) explains the method in words. This page
is the same method with real numbers. `tests/test_worked_example.py` checks
that every number below is still true of the data and the deck.

## What the slide shows

The inventory slide of the Q3 2026 deck reads:

- headline: "The inventories-to-sales ratio held at about 1.35 months of
  sales in Q3 2026."
- table:

  | Ratio | Q2 2026 | Q3 2026 | QoQ | YoY |
  |---|---|---|---|---|
  | All business | 1.35 | 1.35 | 0.00 | -0.07 |
  | Retail | 1.36 | 1.36 | 0.00 | -0.01 |

- bullet: "A year earlier the all-business ratio was 1.42."
- source line: "... retrieved 2026-12-06 ..."
- a line chart with two lines (all business and retail), one point per
  quarter from Q4 2023 to Q3 2026.

The two indicators are ISRATIO (total business inventories to sales ratio)
and RETAILIRSA (retailers' inventories to sales ratio), both from the US
Census Bureau via FRED, both in months of sales. A ratio of 1.35 means the
stock on hand equals 1.35 months of sales.

## Step 1: the monthly numbers

Three quarters are needed for the table: the reported quarter (Q3 2026),
the one before it (Q2 2026) and the same quarter a year earlier (Q3 2025).
These are the rows of `monthly.csv` for them:

| Quarter | Months | ISRATIO | RETAILIRSA |
|---|---|---|---|
| Q3 2025 | Jul, Aug, Sep 2025 | 1.42, 1.42, 1.42 | 1.38, 1.37, 1.38 |
| Q2 2026 | Apr, May, Jun 2026 | 1.36, 1.34, 1.35 | 1.37, 1.36, 1.36 |
| Q3 2026 | Jul, Aug, Sep 2026 | 1.36, 1.35, 1.33 | 1.38, 1.36, 1.35 |

## Step 2: quarter averages

A quarter is the simple average of its three months. Keep all the digits;
nothing is rounded yet.

All business (ISRATIO):

- Q3 2025: (1.42 + 1.42 + 1.42) / 3 = 4.26 / 3 = 1.4200
- Q2 2026: (1.36 + 1.34 + 1.35) / 3 = 4.05 / 3 = 1.3500
- Q3 2026: (1.36 + 1.35 + 1.33) / 3 = 4.04 / 3 = 1.3467 (1.34666...)

Retail (RETAILIRSA):

- Q3 2025: (1.38 + 1.37 + 1.38) / 3 = 4.13 / 3 = 1.3767 (1.37666...)
- Q2 2026: (1.37 + 1.36 + 1.36) / 3 = 4.09 / 3 = 1.3633 (1.36333...)
- Q3 2026: (1.38 + 1.36 + 1.35) / 3 = 4.09 / 3 = 1.3633 (1.36333...)

## Step 3: changes

For the two ratios the change is shown in points (new minus old), not in
percent, because the ratio is already a "months of sales" figure and a
change of 0.01 is easy to read. Still no rounding:

| | QoQ (Q3 2026 minus Q2 2026) | YoY (Q3 2026 minus Q3 2025) |
|---|---|---|
| All business | 1.3467 - 1.3500 = -0.0033 | 1.3467 - 1.4200 = -0.0733 |
| Retail | 1.3633 - 1.3633 = 0.0000 | 1.3633 - 1.3767 = -0.0133 |

## Step 4: round once, at the end

Each number is rounded to two decimals only when it is written on the
slide:

| Figure | Unrounded | On the slide |
|---|---|---|
| All business, Q2 2026 | 1.3500 | 1.35 |
| All business, Q3 2026 | 1.3467 | 1.35 |
| All business, QoQ | -0.0033 | 0.00 |
| All business, YoY | -0.0733 | -0.07 |
| Retail, Q2 2026 | 1.3633 | 1.36 |
| Retail, Q3 2026 | 1.3633 | 1.36 |
| Retail, QoQ | 0.0000 | 0.00 |
| Retail, YoY | -0.0133 | -0.01 |
| All business, a year earlier (bullet) | 1.4200 | 1.42 |

These are the eight table cells and the 1.42 in the bullet. Two things are
worth noticing:

- The all-business ratio did fall a little, by 0.0033, but that is less
  than half of 0.01, so it rounds to 0.00. The slide writes "0.00", not
  "-0.00": a minus sign in front of a zero would hint at a fall the table
  cannot show.
- Rounding happens once, on the unrounded value. Here subtracting the
  rounded levels would give the same answers (1.35 - 1.35 = 0.00,
  1.35 - 1.42 = -0.07, 1.36 - 1.36 = 0.00), but that is luck. Q3 2025
  retail is 1.3767, which rounds to 1.38, and 1.36 - 1.38 = -0.02, while the
  true change is -0.0133, which rounds to -0.01. The slide says -0.01.

## Step 5: the headline

The rule for the inventories-to-sales ratio is written in
`src/supply_qbr/findings.py`: the ratio "rose" or "fell" only if the
quarter-on-quarter change is at least 0.01 months of sales, up or down.
Otherwise it "held at about" its level.

The all-business change is -0.0033. Its size, 0.0033, is below 0.01, so the
sentence is "held at about", followed by the Q3 2026 level rounded to two
decimals, 1.35:

> The inventories-to-sales ratio held at about 1.35 months of sales in
> Q3 2026.

The executive summary slide uses the same finding in its short form,
"inventory ratio flat at 1.35".

## Step 6: the chart

Each chart point is a quarter average, worked out exactly as in step 2,
for the last 12 quarters. The chart keeps all the digits (open the chart
in PowerPoint and choose Edit Data to see them). The last column is what
the chart sheet holds, to four decimals.

All business (ISRATIO):

| Quarter | Three months | Sum | Average |
|---|---|---|---|
| Q4 2023 | 1.43, 1.44, 1.45 | 4.32 | 1.4400 |
| Q1 2024 | 1.46, 1.46, 1.46 | 4.38 | 1.4600 |
| Q2 2024 | 1.46, 1.46, 1.47 | 4.39 | 1.4633 |
| Q3 2024 | 1.46, 1.47, 1.46 | 4.39 | 1.4633 |
| Q4 2024 | 1.46, 1.45, 1.43 | 4.34 | 1.4467 |
| Q1 2025 | 1.45, 1.44, 1.43 | 4.32 | 1.4400 |
| Q2 2025 | 1.43, 1.44, 1.43 | 4.30 | 1.4333 |
| Q3 2025 | 1.42, 1.42, 1.42 | 4.26 | 1.4200 |
| Q4 2025 | 1.43, 1.42, 1.41 | 4.26 | 1.4200 |
| Q1 2026 | 1.40, 1.39, 1.37 | 4.16 | 1.3867 |
| Q2 2026 | 1.36, 1.34, 1.35 | 4.05 | 1.3500 |
| Q3 2026 | 1.36, 1.35, 1.33 | 4.04 | 1.3467 |

Retail (RETAILIRSA):

| Quarter | Three months | Sum | Average |
|---|---|---|---|
| Q4 2023 | 1.35, 1.36, 1.38 | 4.09 | 1.3633 |
| Q1 2024 | 1.39, 1.39, 1.39 | 4.17 | 1.3900 |
| Q2 2024 | 1.40, 1.40, 1.42 | 4.22 | 1.4067 |
| Q3 2024 | 1.41, 1.43, 1.42 | 4.26 | 1.4200 |
| Q4 2024 | 1.41, 1.41, 1.39 | 4.21 | 1.4033 |
| Q1 2025 | 1.40, 1.41, 1.38 | 4.19 | 1.3967 |
| Q2 2025 | 1.38, 1.40, 1.39 | 4.17 | 1.3900 |
| Q3 2025 | 1.38, 1.37, 1.38 | 4.13 | 1.3767 |
| Q4 2025 | 1.38, 1.38, 1.38 | 4.14 | 1.3800 |
| Q1 2026 | 1.39, 1.38, 1.36 | 4.13 | 1.3767 |
| Q2 2026 | 1.37, 1.36, 1.36 | 4.09 | 1.3633 |
| Q3 2026 | 1.38, 1.36, 1.35 | 4.09 | 1.3633 |

The chart tells the same story as the table: the all-business ratio
peaked at about 1.46 in the middle of 2024 and has come down since to
about 1.35, so businesses now hold roughly a tenth of a month less stock per
unit of sales. Retail moved less, from 1.42 at its highest to 1.36.

## Step 7: count the figures

A "figure" is one number in slide text, one table cell or one chart point.
For this slide:

- text: 3 (1.35 in the headline, 1.42 in the bullet, and the download date
  2026-12-06 in the source line; quarter names such as "Q3 2026" are labels,
  not figures);
- table cells: 8 (two rows of four numbers);
- chart points: 24 (two lines of 12 quarters).

That is 35. `supply-qbr verify artifacts/supply-qbr-2026Q3.pptx` prints the
same count for this slide:

```
slide 3 inventory: 35 of 35 figures (3 text, 8 table cells, 24 chart points)
```

and 167 of 167 for the whole deck.

## A percent change: the demand slide

New orders (AMTMNO, in millions of dollars) are shown as percent change,
because a dollar amount has a natural zero and "up 1.2%" is how a manager
reads it. From `monthly.csv`:

- Q3 2025: (603,586 + 611,464 + 612,874) / 3 = 1,827,924 / 3 = 609,308.0
- Q2 2026: (665,895 + 658,836 + 657,790) / 3 = 1,982,521 / 3 = 660,840.3
- Q3 2026: (662,837 + 665,004 + 678,612) / 3 = 2,006,453 / 3 = 668,817.7

Changes, in percent of the earlier quarter:

- QoQ: (668,817.7 - 660,840.3) / 660,840.3 = 7,977.3 / 660,840.3 = +1.207%,
  shown as +1.2%;
- YoY: (668,817.7 - 609,308.0) / 609,308.0 = 59,509.7 / 609,308.0 = +9.767%,
  shown as +9.8%.

The levels are shown in billions (divide by 1,000): $660.8bn and $668.8bn,
and $609.3bn a year earlier. The demand slide's table reads
"$660.8bn, $668.8bn, +1.2%, +9.8%". The rule for new orders is that a move
of 1 percent or more is a rise or fall; 1.207% is above 1, so the headline
says "Manufacturers' new orders rose 1.2% on the previous quarter in
Q3 2026."

## What happens when a number is wrong

Suppose someone opens the deck and "corrects" the all-business QoQ cell
from 0.00 to -0.01, reasoning that the ratio did go down. The verifier,
run on that edited copy, prints:

```
slide 3 inventory: 34 of 35 figures (3 text, 8 table cells, 24 chart points)
...
verify: 166 of 167 figures match
  slide 3 cell (1,3): '-0.01' != '0.00'
```

and exits with an error. Cell (1,3) is row 1 (all business, counting the
header as row 0) and column 3 (QoQ, counting the label column as column 0).
The verifier does not compare with the deck as it was built; it works the
value out again from the database, as in steps 2 to 4 above, and
-0.0033 rounds to 0.00.

## What this does not show

The verifier checks that a number in a sentence is a true value for that
slide, not that it is in the right sentence. On this slide that gap does
not matter, because the only numbers in text are 1.35, 1.42 and the date,
but [HOW_IT_WORKS.md](HOW_IT_WORKS.md) ("Why the numbers can be trusted")
gives an example where it does.
