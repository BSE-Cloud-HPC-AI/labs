-- q3 the same window, one wiki (wiki is a cluster column)
SELECT title, SUM(views) AS v
FROM `{{TABLE}}`
WHERE datehour >= '{{START}}' AND datehour < '{{END}}'
  AND wiki = '{{WIKI}}'
GROUP BY title
ORDER BY v DESC
LIMIT 10
