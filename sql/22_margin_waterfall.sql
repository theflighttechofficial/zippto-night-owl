-- What: average rupees per order at each margin step, night next to day, since launch.
-- Why: shows which step makes night orders different from day orders.
-- Edge case: the store cost row also includes store-nights with zero orders, so it is the full cost per night order.

CREATE OR REPLACE TABLE margin_waterfall AS
WITH totals AS (
    SELECT is_night, count(*) AS orders,
           sum(gmv) AS gmv, sum(discount) AS discount, sum(goods_margin) AS goods_margin,
           sum(delivery_fee) AS delivery_fee, sum(net_revenue) AS net_revenue,
           sum(rider_cost) AS rider_cost, sum(packaging_cost) AS packaging_cost,
           sum(margin_before_store) AS margin_before_store,
           sum(store_cost_alloc)
             + CASE WHEN is_night THEN (SELECT sum(unallocated_cost) FROM store_nights) ELSE 0 END AS store_cost
    FROM order_margin
    WHERE since_launch
    GROUP BY is_night
),
steps AS (
    -- 'change' rows are added up; 'subtotal' rows are the running total at that point.
    SELECT t.is_night, s.*, CAST(s.total AS DOUBLE) / t.orders AS per_order
    FROM totals t, LATERAL (VALUES
        (1,  'gmv',                 'change',   CAST(gmv AS DOUBLE)),
        (2,  'discount',            'change',   -discount),
        (3,  'cost_of_goods',       'change',   goods_margin - (gmv - discount)),
        (4,  'goods_margin',        'subtotal', goods_margin),
        (5,  'delivery_fee',        'change',   delivery_fee),
        (6,  'net_revenue',         'subtotal', net_revenue),
        (7,  'rider_cost',          'change',   -rider_cost),
        (8,  'packaging_cost',      'change',   -packaging_cost),
        (9,  'margin_before_store', 'subtotal', margin_before_store),
        (10, 'night_store_cost',    'change',   0 - store_cost),
        (11, 'contribution_margin', 'subtotal', margin_before_store - store_cost)
    ) s(step_no, step, kind, total)
)
SELECT step_no, step, kind,
       round(max(per_order) FILTER (WHERE is_night), 6)     AS night_per_order,
       round(max(per_order) FILTER (WHERE NOT is_night), 6) AS day_per_order
FROM steps
GROUP BY ALL;
