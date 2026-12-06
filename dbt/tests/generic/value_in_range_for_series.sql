{% test value_in_range_for_series(model, column_name, series_id, min_value, max_value) %}
-- Fails with every row of one series whose value is outside [min, max].
-- Each series has its own unit (dollars, months of sales, an index, standard
-- deviations), so one range for the whole column would catch nothing.
SELECT *
FROM {{ model }}
WHERE series_id = '{{ series_id }}'
  AND ({{ column_name }} < {{ min_value }} OR {{ column_name }} > {{ max_value }})
{% endtest %}
