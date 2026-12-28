-- q4 same window and wiki, one number instead of ten titles (no title column)
SELECT SUM(views) AS v
FROM `{{TABLE}}`
WHERE datehour >= '{{START}}' AND datehour < '{{END}}'
  AND wiki = '{{WIKI}}'
