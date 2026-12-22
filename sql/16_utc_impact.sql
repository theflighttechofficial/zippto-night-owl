-- What: counts delivered orders since launch by their true bucket and the bucket they get without the UTC fix.
-- Why: shows how far the night and day numbers would be off if legacy_pos times were read as IST.
-- Edge case: since_launch uses the true time in both cases, so only the night/day label changes.

CREATE OR REPLACE TABLE utc_impact AS
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS true_bucket,
       CASE WHEN hour(unfixed_ts) < 4 THEN 'night' ELSE 'day' END AS bucket_without_fix,
       count(*) AS orders
FROM (
    SELECT is_night,
           CASE WHEN source_system = 'legacy_pos' THEN ts_ist - INTERVAL 330 MINUTE ELSE ts_ist END AS unfixed_ts
    FROM orders_delivered
    WHERE since_launch
)
GROUP BY ALL;
