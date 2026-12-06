# Test fixtures

`synthetic_monthly.csv` is **synthetic**: hand-written round numbers chosen so
quarterly averages and changes can be worked out on paper. It is not real data
and is never used in the committed decks. The expected values in the tests
are worked out in comments next to each assertion.

`synthetic_full.csv` is also **synthetic**. It covers 2022 Q1 to 2024 Q4
(quarter i = 0..11) for all five series, with the same value in each of a
quarter's three months, so every quarter average equals that value:

| Series | Value in quarter i |
|---|---|
| AMTMNO | 500,000 + 10,000 * i |
| ISRATIO | 1.50 - 0.02 * i |
| RETAILIRSA | 1.30 |
| TSIFRGHT | 130 + 0.5 * i |
| GSCPI | 0.5, except 1.5 in 2022 Q2 (i = 1) and -1.5 in 2024 Q4 (i = 11) |
