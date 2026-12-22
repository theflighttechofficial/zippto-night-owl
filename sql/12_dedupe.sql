-- What: keeps one row per order_id.
-- Why: an extra copy would count the same order, or the same refund, twice.
-- Edge case: most copies are not identical (other system or city spelling), so SELECT DISTINCT * would miss them.

-- The sort makes the choice the same on every run. 'app' sorts before 'legacy_pos', so the app copy wins.
CREATE OR REPLACE TABLE orders_dedup AS
SELECT *
FROM orders_city
QUALIFY row_number() OVER (PARTITION BY order_id ORDER BY source_system, created_at, city_raw) = 1;

-- Two log lines: copies where every column is the same, then copies that differ somewhere.
CREATE OR REPLACE TEMP TABLE dedupe_counts AS
SELECT (SELECT count(*) FROM orders_city)                         AS all_rows,
       (SELECT count(*) FROM (SELECT DISTINCT * FROM orders_city)) AS distinct_rows,
       (SELECT count(*) FROM orders_dedup)                        AS kept_rows;

INSERT INTO dq_log
SELECT '12_dedupe', 'exact copy: every column is the same', 'keep one row per order_id',
       all_rows, all_rows - distinct_rows, distinct_rows
FROM dedupe_counts;

INSERT INTO dq_log
SELECT '12_dedupe', 'copy with the same order_id but different text in some column',
       'keep the first row by source_system, created_at, city_raw',
       distinct_rows, distinct_rows - kept_rows, kept_rows
FROM dedupe_counts;

INSERT INTO clean_checks
SELECT '12_dedupe', 'one row for every order_id in the raw data', (SELECT count(DISTINCT order_id) FROM raw_orders),
       abs(count(*) - (SELECT count(DISTINCT order_id) FROM raw_orders)) + count(*) - count(DISTINCT order_id)
FROM orders_dedup;

-- Proof that the choice of copy cannot change an answer: leave out the 3 raw text columns
-- (source_system, created_at, city_raw) and every order_id must have exactly one version of all the others.
INSERT INTO clean_checks
SELECT '12_dedupe', 'copies agree on every column except the 3 raw text ones',
       count(DISTINCT order_id), count(*) - count(DISTINCT order_id)
FROM (SELECT DISTINCT * EXCLUDE (source_system, created_at, city_raw) FROM orders_city);
