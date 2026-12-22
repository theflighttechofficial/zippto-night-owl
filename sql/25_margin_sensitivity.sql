-- What: margin per order under three rules for refunds: ignored (main), minus 22% of the refund, minus all of it.
-- Why: the given definition leaves refunds out, so this shows if the answer would change with them in.
-- Edge case: the 22% is the goods margin rate from the cost file, so it follows that file if it changes.

CREATE OR REPLACE TABLE margin_sensitivity AS
WITH definitions AS (
    SELECT 1 AS definition_no, 'main: refunds not subtracted' AS definition, 0 AS refund_share
    UNION ALL SELECT 2, 'minus the goods margin rate x refund', goods_margin_rate FROM costs
    UNION ALL SELECT 3, 'minus the full refund', 1
),
totals AS (
    SELECT coalesce(city, 'All cities') AS city, is_night, count(*) AS orders,
           CAST(sum(margin_before_store) AS DOUBLE) AS margin_before_store,
           CAST(sum(refund_amt) AS DOUBLE) AS refunds
    FROM order_margin WHERE since_launch GROUP BY GROUPING SETS ((city, is_night), (is_night))
),
store_cost AS (
    SELECT coalesce(city, 'All cities') AS city, true AS is_night, CAST(sum(store_night_cost) AS DOUBLE) AS store_cost
    FROM store_nights GROUP BY ROLLUP (city)
)
SELECT d.definition_no, d.definition, CAST(d.refund_share AS DOUBLE) AS refund_share, t.city,
       CASE WHEN t.is_night THEN 'night' ELSE 'day' END AS bucket, t.orders,
       round((margin_before_store - d.refund_share * refunds) / orders, 6) AS margin_before_store_per_order,
       round((margin_before_store - d.refund_share * refunds - coalesce(s.store_cost, 0)) / orders, 6)
           AS contribution_margin_per_order
FROM totals t
CROSS JOIN definitions d
LEFT JOIN store_cost s ON s.city = t.city AND s.is_night = t.is_night;
