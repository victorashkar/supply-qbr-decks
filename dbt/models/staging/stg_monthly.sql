-- One row per series and month, typed, straight from the committed extract.
-- No cleaning happens here: a bad value should fail a schema test, not be
-- quietly fixed.
SELECT
    CAST(series_id AS VARCHAR) AS series_id,
    CAST(month AS DATE) AS month,
    CAST(value AS DOUBLE) AS value
FROM read_csv(
    '{{ var("monthly_csv") }}',
    header = true,
    columns = {'series_id': 'VARCHAR', 'month': 'DATE', 'value': 'DOUBLE'}
)
