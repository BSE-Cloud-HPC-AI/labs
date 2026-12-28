-- q0 no filter at all (this one is meant to fail: read the error, it costs nothing)
SELECT title, SUM(views) AS v
FROM `{{TABLE}}`
GROUP BY title
ORDER BY v DESC
LIMIT 10
