-- What: charges the nightly store cost to that store-night's orders and gives the contribution margin.
-- Why: a night store costs the same with 1 order or 100, so the cost per order depends on how busy the night was.
-- Edge case: a store-night with zero orders has nobody to charge; its cost stays in unallocated_cost and still counts for the city.

-- The nights come from a fixed calendar, so a night without orders cannot go missing.
CREATE OR REPLACE TABLE store_nights AS
SELECT s.store_id, s.city, CAST(d.night AS DATE) AS night, c.store_night_cost,
       coalesce(n.night_orders, 0) AS night_orders,
       CASE WHEN n.night_orders IS NULL THEN c.store_night_cost ELSE 0 END AS unallocated_cost
FROM raw_stores s
CROSS JOIN (SELECT unnest(generate_series(DATE '2026-09-28', DATE '2026-11-22', INTERVAL 1 DAY)) AS night) d
CROSS JOIN costs c
LEFT JOIN (
    SELECT store_id, CAST(ts_ist AS DATE) AS night, count(*) AS night_orders
    FROM margin_steps WHERE is_night GROUP BY ALL
) n ON n.store_id = s.store_id AND n.night = CAST(d.night AS DATE)
WHERE s.night_enabled = 'True';

-- The division is not rounded, so the shares of one store-night add back to its full cost.
CREATE OR REPLACE TABLE order_margin AS
SELECT m.*,
       CASE WHEN m.is_night THEN CAST(sn.store_night_cost AS DOUBLE) / sn.night_orders ELSE 0 END AS store_cost_alloc,
       m.margin_before_store - store_cost_alloc AS contribution_margin
FROM margin_steps m
LEFT JOIN store_nights sn
       ON m.is_night AND sn.store_id = m.store_id AND sn.night = CAST(m.ts_ist AS DATE);

INSERT INTO clean_counts
SELECT '21_night_store_cost', 'store-nights since launch', count(*) FROM store_nights;
INSERT INTO clean_counts
SELECT '21_night_store_cost', 'store-nights with zero orders', count(*) FROM store_nights WHERE night_orders = 0;

INSERT INTO clean_checks
SELECT '21_night_store_cost', 'every night order belongs to a store-night in the calendar', count(*),
       count(*) FILTER (WHERE contribution_margin IS NULL)
FROM order_margin WHERE is_night;
INSERT INTO clean_checks
SELECT '21_night_store_cost', 'allocated plus unallocated cost equals the full store cost', count(*),
       CASE WHEN abs((SELECT sum(store_cost_alloc) FROM order_margin) + sum(unallocated_cost) - sum(store_night_cost)) < 0.01
            THEN 0 ELSE 1 END
FROM store_nights;
