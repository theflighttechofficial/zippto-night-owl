-- What: answers under other readings of a question, used only as footnotes.
-- Why: shows how much an answer depends on its definition; the main answers follow questions.md.
-- Edge case: with the refund's own time, refunds paid after launch for orders placed before launch come in.

CREATE OR REPLACE TABLE alternatives (q_id VARCHAR, alternative VARCHAR, part VARCHAR, value DOUBLE, unit VARCHAR);

INSERT INTO alternatives
SELECT 'Q5', 'on time only if delivered strictly under the promised minutes',
       CASE WHEN is_night THEN 'night' ELSE 'day' END,
       100.0 * count(*) FILTER (WHERE delivered_minutes < promised_minutes) / count(*), '%'
FROM orders_delivered WHERE since_launch GROUP BY is_night ORDER BY is_night DESC;

-- Night orders are promised in more minutes than day orders, so the main answer uses two different targets.
INSERT INTO alternatives
SELECT 'Q5', 'night and day both measured against the day promise', CASE WHEN is_night THEN 'night' ELSE 'day' END,
       100.0 * count(*) FILTER (WHERE delivered_minutes <= (SELECT max(promised_minutes) FROM orders_delivered WHERE NOT is_night))
             / count(*), '%'
FROM orders_delivered WHERE since_launch GROUP BY is_night ORDER BY is_night DESC;

INSERT INTO alternatives
SELECT 'Q7', 'total night loss of the city instead of loss per order', m.city,
       sum(m.margin_before_store) - any_value(s.store_cost), 'INR'
FROM order_margin m
JOIN (SELECT city, sum(store_night_cost) AS store_cost FROM store_nights GROUP BY city) s USING (city)
WHERE m.is_night AND m.since_launch
GROUP BY m.city ORDER BY 4 LIMIT 1;

INSERT INTO alternatives
SELECT 'Q8', 'ordered on 2 or more different nights, instead of 2 or more orders', 'night',
       100.0 * count(*) FILTER (WHERE nights >= 2) / count(*), '%'
FROM (
    SELECT customer_id, count(DISTINCT CAST(ts_ist AS DATE)) AS nights
    FROM orders_delivered WHERE is_night AND since_launch GROUP BY customer_id
);

INSERT INTO alternatives
SELECT 'Q9', 'share of orders with a refund, instead of refunded GMV', CASE WHEN is_night THEN 'night' ELSE 'day' END,
       100.0 * count(*) FILTER (WHERE refund_amt > 0) / count(*), '%'
FROM orders_delivered WHERE since_launch GROUP BY is_night ORDER BY is_night DESC;

INSERT INTO alternatives
SELECT 'Q9', 'refunds placed by their own time, instead of the time of the order',
       CASE WHEN g.is_night THEN 'night' ELSE 'day' END, 100.0 * r.refunds / g.gmv, '%'
FROM (SELECT is_night, sum(gmv) AS gmv FROM orders_delivered WHERE since_launch GROUP BY is_night) g
JOIN (SELECT hour(refund_ts_ist) < 4 AS is_night, sum(refund_amt) AS refunds
      FROM refunds WHERE refund_ts_ist >= TIMESTAMP '2026-09-28 00:00:00' GROUP BY ALL) r USING (is_night)
ORDER BY g.is_night DESC;

INSERT INTO alternatives
SELECT 'Q10', 'test orders removed before counting duplicates', 'all', count(*) - count(DISTINCT order_id), 'rows'
FROM raw_orders WHERE is_test = 'False';

INSERT INTO alternatives
WITH per_group AS (
    SELECT e.experiment_group, count(*) / count(DISTINCT o.customer_id) AS orders_per_user
    FROM orders_delivered o JOIN raw_experiment_assignment e USING (customer_id)
    WHERE o.is_night AND o.since_launch GROUP BY e.experiment_group
),
both_groups AS (
    SELECT max(orders_per_user) FILTER (WHERE experiment_group = 'free_delivery') AS free_delivery,
           max(orders_per_user) FILTER (WHERE experiment_group = 'control')       AS control
    FROM per_group
)
SELECT 'Q12', 'only users who ordered at night, instead of all assigned users', unnest(['free_delivery', 'control', 'lift']),
       unnest([free_delivery, control, 100.0 * (free_delivery - control) / control]),
       unnest(['orders per user', 'orders per user', '%'])
FROM both_groups;
