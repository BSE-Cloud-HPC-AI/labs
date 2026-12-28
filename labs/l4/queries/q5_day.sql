-- q5 the first day of the window only, same wiki, ten titles again
SELECT title, SUM(views) AS v
FROM `{{TABLE}}`
WHERE datehour >= '{{START}}' AND datehour < '{{DAY_END}}'
  AND wiki = '{{WIKI}}'
GROUP BY title
ORDER BY v DESC
LIMIT 10
