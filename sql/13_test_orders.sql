-- What: removes test orders (is_test = 'True').
-- Why: they are not real sales; every one has a gmv of 1 rupee and the same made-up customer.
-- Edge case: some test orders were also logged twice, so raw rows and unique orders are counted separately.

CREATE OR REPLACE TABLE orders_real AS
SELECT * FROM orders_dedup WHERE is_test = 'False';

INSERT INTO dq_log
SELECT '13_test_orders', 'test order', 'remove rows where is_test is True',
       (SELECT count(*) FROM orders_dedup),
       (SELECT count(*) FROM orders_dedup WHERE is_test = 'True'),
       (SELECT count(*) FROM orders_real);

INSERT INTO clean_counts
SELECT '13_test_orders', 'test orders: raw rows', count(*) FROM raw_orders WHERE is_test = 'True';
INSERT INTO clean_counts
SELECT '13_test_orders', 'test orders: unique orders', count(*) FROM orders_dedup WHERE is_test = 'True';
INSERT INTO clean_counts
SELECT '13_test_orders', 'duplicate rows if duplicates are removed first (this build)', count(*) - count(DISTINCT order_id)
FROM raw_orders;
INSERT INTO clean_counts
SELECT '13_test_orders', 'duplicate rows if test orders are removed first', count(*) - count(DISTINCT order_id)
FROM raw_orders WHERE is_test = 'False';

-- Three other signs of a test order. Each must agree with the flag on every row, in both directions.
INSERT INTO clean_checks
SELECT '13_test_orders', 'is_test agrees with order_id starting with T', count(*),
       count(*) FILTER (WHERE (is_test = 'True') IS DISTINCT FROM (order_id LIKE 'T%'))
FROM raw_orders;
INSERT INTO clean_checks
SELECT '13_test_orders', 'is_test agrees with customer C_TEST_QA', count(*),
       count(*) FILTER (WHERE (is_test = 'True') IS DISTINCT FROM (customer_id = 'C_TEST_QA'))
FROM raw_orders;
INSERT INTO clean_checks
SELECT '13_test_orders', 'is_test agrees with gmv = 1', count(*),
       count(*) FILTER (WHERE (is_test = 'True') IS DISTINCT FROM (try_cast(gmv AS DECIMAL(10, 2)) = 1))
FROM raw_orders;
