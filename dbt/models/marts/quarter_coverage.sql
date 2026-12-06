-- Months present in every quarter, complete or not. The deck builder uses it
-- to say how many of the three months an incomplete quarter has.
SELECT
    series_id,
    year(month) || 'Q' || quarter(month) AS quarter,
    count(*) AS n_months
FROM {{ ref('stg_monthly') }}
GROUP BY ALL
