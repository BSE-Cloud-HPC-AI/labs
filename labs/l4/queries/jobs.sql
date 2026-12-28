-- jobs: what Google recorded about YOUR query jobs in the last 3 hours. Free to run (reads metadata, not data).
-- Run it, then: Save results > Copy to clipboard, and paste into bq_jobs.tsv
SELECT
  REGEXP_EXTRACT(query, r'^-- (q[0-9])') AS tag,
  project_id,
  job_id,
  total_bytes_processed AS processed,
  total_bytes_billed AS billed,
  cache_hit,
  REGEXP_EXTRACT(query, r"datehour >= '([0-9-]+)'") AS start_date,
  REGEXP_EXTRACT(query, r"wiki = '([a-z.]+)'") AS wiki,
  FORMAT_TIMESTAMP('%Y-%m-%dT%H:%MZ', creation_time) AS created
FROM `region-us`.INFORMATION_SCHEMA.JOBS_BY_USER
WHERE creation_time > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 3 HOUR)
  AND job_type = 'QUERY' AND state = 'DONE' AND error_result IS NULL
  AND query LIKE '-- q%pageviews_2025%'
ORDER BY creation_time
