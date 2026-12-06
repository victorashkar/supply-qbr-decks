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

`synthetic_watch.csv` is also **synthetic**, with the same layout (2022 Q1 to
2024 Q4, one value per quarter repeated in its three months). It is built so
that all four watch-list rules trigger at 2024 Q4:

| Series | Value in quarter i |
|---|---|
| AMTMNO | 500,000 + 10,000 * i up to i = 10 (600,000), then 588,000 at i = 11 (-2.0%) |
| ISRATIO | 1.30, then 1.32 at i = 10 and 1.35 at i = 11 (+0.02, +0.03) |
| RETAILIRSA | 1.30 |
| TSIFRGHT | 200, then 196 at i = 10 (-2.0%) and 191.1 at i = 11 (-2.5%) |
| GSCPI | 0.5, except 1.25 at i = 11 |

At 2024 Q4 `synthetic_full.csv` triggers none of the four rules (ratio
falling, orders and freight rising, GSCPI -1.5), so it is the empty-list case.

`provenance.json` is a frozen copy of `data/extract/provenance.json` from the
2026-12-06 fetch (real retrieval date, GSCPI vintage, URLs and checksums). It
is copied so the method and sources tests do not change when the data is
fetched again.
