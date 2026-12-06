{% test three_months_per_quarter(model, monthly) %}
-- Every quarter the rollup reports must rest on exactly three distinct
-- months of the staging table. Fails with each quarter that does not.
WITH months AS (
    SELECT
        series_id,
        year(month) || 'Q' || quarter(month) AS quarter,
        count(DISTINCT month) AS n_months
    FROM {{ monthly }}
    GROUP BY ALL
)
SELECT q.series_id, q.quarter, coalesce(m.n_months, 0) AS n_months
FROM {{ model }} q
LEFT JOIN months m ON m.series_id = q.series_id AND m.quarter = q.quarter
WHERE coalesce(m.n_months, 0) <> 3
{% endtest %}
