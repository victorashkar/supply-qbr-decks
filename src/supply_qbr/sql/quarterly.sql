-- Quarterly rollup of the tidy monthly table.
-- A quarter is kept only when all three of its months are present, so a
-- half-released quarter can never be reported as if it were complete.
-- Changes are joined on a running quarter index (year * 4 + quarter - 1)
-- rather than LAG(), so a gap in the data gives NULL instead of comparing
-- against the wrong quarter.
CREATE OR REPLACE VIEW quarterly AS
WITH q AS (
    SELECT
        series_id,
        year(month) AS year,
        quarter(month) AS qtr,
        year(month) * 4 + quarter(month) - 1 AS qidx,
        count(*) AS n_months,
        avg(value) AS avg_value
    FROM monthly
    GROUP BY ALL
),
complete AS (
    SELECT * FROM q WHERE n_months = 3
)
SELECT
    c.series_id,
    c.year || 'Q' || c.qtr AS quarter,
    c.year,
    c.qtr,
    c.qidx,
    c.avg_value,
    p.avg_value AS prev_q_value,
    c.avg_value - p.avg_value AS qoq_diff,
    100 * (c.avg_value - p.avg_value) / p.avg_value AS qoq_pct,
    y.avg_value AS prev_y_value,
    c.avg_value - y.avg_value AS yoy_diff,
    100 * (c.avg_value - y.avg_value) / y.avg_value AS yoy_pct
FROM complete c
LEFT JOIN complete p ON p.series_id = c.series_id AND p.qidx = c.qidx - 1
LEFT JOIN complete y ON y.series_id = c.series_id AND y.qidx = c.qidx - 4;

-- Months that make up incomplete quarters, kept for error messages.
CREATE OR REPLACE VIEW quarter_coverage AS
SELECT
    series_id,
    year(month) || 'Q' || quarter(month) AS quarter,
    count(*) AS n_months
FROM monthly
GROUP BY ALL;
