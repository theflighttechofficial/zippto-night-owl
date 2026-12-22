-- What: how many orders a store-night needs to pay for itself, against how many it gets, by city.
-- Why: turns the loss into a target: with this many more orders per night, the store covers its cost.
-- Edge case: if an order loses money before store cost, more orders never help, so breakeven is left empty.

CREATE OR REPLACE TABLE breakeven_by_city AS
WITH nights AS (
    SELECT coalesce(city, 'All cities') AS city, count(*) AS store_nights, sum(night_orders) AS night_orders,
           sum(store_night_cost) AS store_cost
    FROM store_nights GROUP BY ROLLUP (city)
),
margins AS (
    SELECT coalesce(city, 'All cities') AS city, sum(margin_before_store) AS margin_before_store
    FROM order_margin WHERE is_night AND since_launch GROUP BY ROLLUP (city)
),
per_unit AS (
    SELECT *, CAST(margin_before_store AS DOUBLE) / night_orders AS margin_per_order,
           CAST(store_cost AS DOUBLE) / store_nights AS cost_per_store_night,
           CAST(night_orders AS DOUBLE) / store_nights AS actual_orders,
           CASE WHEN margin_per_order > 0 THEN cost_per_store_night / margin_per_order END AS breakeven_orders
    FROM nights JOIN margins USING (city)
)
SELECT city, store_nights, CAST(night_orders AS BIGINT) AS night_orders,
       round(margin_per_order, 6)                 AS margin_before_store_per_order,
       round(breakeven_orders, 6)                 AS breakeven_orders_per_store_night,
       round(actual_orders, 6)                    AS actual_orders_per_store_night,
       round(actual_orders - breakeven_orders, 6) AS gap_orders_per_store_night,
       round(CAST(margin_before_store - store_cost AS DOUBLE) / night_orders, 6) AS contribution_margin_per_order,
       round(CAST(margin_before_store - store_cost AS DOUBLE), 6)               AS contribution_margin_total
FROM per_unit;
