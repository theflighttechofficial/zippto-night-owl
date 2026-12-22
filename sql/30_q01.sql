-- What: number of delivered orders after cleaning, all 16 weeks.
-- Why: this is the base every other answer is built on.
-- Edge case: refunded orders were delivered, so they count; cancelled orders do not.
SELECT 'all' AS part, count(*) AS value, 'orders' AS unit
FROM orders_delivered;
