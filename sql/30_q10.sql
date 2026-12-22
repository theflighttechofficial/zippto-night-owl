-- What: raw order rows beyond the first for each order_id.
-- Why: this is how many duplicate rows the cleaning removed.
-- Edge case: counted on all raw rows, so duplicate copies of test orders and refunds are included.
SELECT 'all' AS part, count(*) - count(DISTINCT order_id) AS value, 'rows' AS unit
FROM raw_orders;
