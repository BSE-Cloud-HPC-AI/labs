-- q1 the lazy filter: the whole of 2025 (a filter on datehour, so the table accepts it, but it prunes nothing)
SELECT title, SUM(views) AS v
FROM `{{TABLE}}`
WHERE datehour >= '2025-01-01' AND datehour < '2026-01-01'
GROUP BY title
ORDER BY v DESC
LIMIT 10
