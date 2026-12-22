-- What: of customers with at least 1 delivered night order since launch, the percentage with 2 or more.
-- Why: shows if people come back to night delivery after trying it.
-- Edge case: two orders in the same night count as a repeat, because the question counts orders, not nights.
SELECT 'night' AS part, 100.0 * count(*) FILTER (WHERE night_orders >= 2) / count(*) AS value, '%' AS unit
FROM (
    SELECT customer_id, count(*) AS night_orders
    FROM orders_delivered
    WHERE is_night AND since_launch
    GROUP BY customer_id
);
