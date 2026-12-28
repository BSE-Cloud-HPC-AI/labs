-- q2 your group's 7-day window, all wikis
SELECT title, SUM(views) AS v
FROM `{{TABLE}}`
WHERE datehour >= '{{START}}' AND datehour < '{{END}}'
GROUP BY title
ORDER BY v DESC
LIMIT 10
