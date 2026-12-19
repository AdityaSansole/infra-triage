-- PostgreSQL 16. Counts snapshots, not unique outages.
WITH observations AS (
  SELECT created_utc::timestamptz AS observed,
         evidence->>'source' AS resource,
         COALESCE(result->>'prediction', result->>'suggestion', 'unscored') AS category,
         result->>'severity' AS severity,
         (result->>'anomaly')::boolean AS anomaly,
         (evidence->>'cpu')::numeric AS cpu
  FROM cases
  WHERE evidence->>'source' <> 'synthetic'
)
SELECT date_trunc('hour', observed) AS bucket, resource, category,
       count(*) AS snapshots,
       count(*) FILTER (WHERE anomaly) AS unusual,
       count(*) FILTER (WHERE severity = 'review') AS deferred,
       percentile_cont(0.95) WITHIN GROUP (ORDER BY cpu) AS p95_cpu
FROM observations
GROUP BY 1,2,3 ORDER BY snapshots DESC, bucket DESC;
