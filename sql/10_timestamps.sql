-- What: adds ts_ist, the order time in IST, as a plain TIMESTAMP (no time zone attached).
-- Why: legacy_pos rows are in UTC and app rows are in IST, but night and day are defined in IST.
-- Edge case: a row with an unknown source_system or a different text format gets NULL here, and the check below stops the build.

CREATE OR REPLACE TABLE orders_ts AS
SELECT *,
       CASE source_system
           WHEN 'legacy_pos' THEN try_strptime(created_at, '%Y-%m-%dT%H:%M:%SZ') + INTERVAL 330 MINUTE
           WHEN 'app'        THEN try_strptime(created_at, '%Y-%m-%d %H:%M:%S')
       END AS ts_ist
FROM raw_orders;

INSERT INTO dq_log
SELECT '10_timestamps',
       'legacy_pos timestamps are in UTC',
       'add 5 h 30 min to legacy_pos rows, keep app rows as they are',
       (SELECT count(*) FROM raw_orders),
       (SELECT count(*) FROM orders_ts WHERE source_system = 'legacy_pos'),
       (SELECT count(*) FROM orders_ts);

INSERT INTO clean_checks
SELECT '10_timestamps', 'every created_at parses', count(*), count(*) FILTER (WHERE ts_ist IS NULL)
FROM orders_ts;

INSERT INTO clean_checks
SELECT '10_timestamps', 'ts_ist is a plain TIMESTAMP', count(*), count(*) FILTER (WHERE typeof(ts_ist) <> 'TIMESTAMP')
FROM orders_ts;

-- Proof: orders logged by both systems must land on the same instant after the fix.
INSERT INTO clean_checks
SELECT '10_timestamps', 'order_ids logged by both systems have one ts_ist', count(*), count(*) FILTER (WHERE instants <> 1)
FROM (
    SELECT order_id, count(DISTINCT ts_ist) AS instants
    FROM orders_ts
    GROUP BY order_id
    HAVING count(DISTINCT source_system) = 2
);
