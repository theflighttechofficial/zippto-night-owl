-- What: orders and margin for every hour band in every city, since launch.
-- Why: shows if the loss is spread over the whole day or sits in one band or one city.
-- Edge case: the grid is built first, so band 04-06 shows 0 orders instead of being missing; its per-order values are empty.

CREATE OR REPLACE TABLE margin_by_band_city AS
WITH grid AS (
    SELECT b.hour_band, c.city FROM hour_bands b CROSS JOIN (SELECT DISTINCT city FROM raw_stores) c
),
band_totals AS (
    SELECT hour_band, city, count(*) AS orders, sum(margin_before_store) AS margin_before_store,
           sum(store_cost_alloc) AS allocated_cost
    FROM order_margin WHERE since_launch GROUP BY ALL
),
unallocated AS (
    SELECT '00-04' AS hour_band, city, sum(unallocated_cost) AS unallocated_cost FROM store_nights GROUP BY ALL
),
joined AS (
    SELECT g.hour_band, g.city, coalesce(t.orders, 0) AS orders,
           CAST(coalesce(t.margin_before_store, 0) AS DOUBLE) AS margin_before_store,
           coalesce(t.allocated_cost, 0) + coalesce(u.unallocated_cost, 0) AS store_cost
    FROM grid g
    LEFT JOIN band_totals t USING (hour_band, city)
    LEFT JOIN unallocated u USING (hour_band, city)
)
SELECT hour_band, city, orders,
       round(margin_before_store, 6)                                 AS margin_before_store_total,
       round(store_cost, 6)                                          AS store_cost_total,
       round(margin_before_store - store_cost, 6)                    AS contribution_margin_total,
       round(margin_before_store / nullif(orders, 0), 6)             AS margin_before_store_per_order,
       round((margin_before_store - store_cost) / nullif(orders, 0), 6) AS contribution_margin_per_order
FROM joined;
