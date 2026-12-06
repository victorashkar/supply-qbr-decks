{% test unique_combination(model, columns) %}
-- Fails with one row per key that appears more than once.
SELECT {{ columns | join(', ') }}, count(*) AS n_rows
FROM {{ model }}
GROUP BY {{ columns | join(', ') }}
HAVING count(*) > 1
{% endtest %}
