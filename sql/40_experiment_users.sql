-- What: one row per assigned customer with orders and margin before and after launch, for the experiment readout.
-- Why: the experiment assigned customers, not orders, so the customer is the unit to compare.
-- Edge case: a customer with no orders stays in with zeros, because the join starts from the assignment list.

CREATE OR REPLACE TABLE experiment_users AS
SELECT e.customer_id, e.experiment_group, c.city,
       -- the 8 weeks before launch (there was no night delivery, so all of these are day orders)
       count(o.order_id) FILTER (WHERE NOT o.since_launch)                       AS pre_orders,
       coalesce(sum(o.gmv) FILTER (WHERE NOT o.since_launch), 0)                 AS pre_gmv,
       -- the 8 weeks since launch
       count(o.order_id) FILTER (WHERE o.since_launch AND NOT o.is_night)        AS day_orders,
       count(o.order_id) FILTER (WHERE o.is_night)                               AS night_orders,
       coalesce(sum(o.margin_before_store) FILTER (WHERE o.is_night), 0)         AS night_margin,
       coalesce(sum(o.margin_before_store) FILTER (WHERE o.since_launch), 0)     AS total_margin,
       coalesce(sum(o.margin_before_store) FILTER (WHERE o.is_night AND o.week_no >= 15), 0) AS night_margin_weeks_7_8,
       -- experiment week 1 is week_no 9
       count(o.order_id) FILTER (WHERE o.is_night AND o.week_no = 9)  AS night_week_1,
       count(o.order_id) FILTER (WHERE o.is_night AND o.week_no = 10) AS night_week_2,
       count(o.order_id) FILTER (WHERE o.is_night AND o.week_no = 11) AS night_week_3,
       count(o.order_id) FILTER (WHERE o.is_night AND o.week_no = 12) AS night_week_4,
       count(o.order_id) FILTER (WHERE o.is_night AND o.week_no = 13) AS night_week_5,
       count(o.order_id) FILTER (WHERE o.is_night AND o.week_no = 14) AS night_week_6,
       count(o.order_id) FILTER (WHERE o.is_night AND o.week_no = 15) AS night_week_7,
       count(o.order_id) FILTER (WHERE o.is_night AND o.week_no = 16) AS night_week_8
FROM raw_experiment_assignment e
LEFT JOIN raw_customers c USING (customer_id)
LEFT JOIN order_margin o USING (customer_id)
GROUP BY e.customer_id, e.experiment_group, c.city
ORDER BY e.customer_id;

INSERT INTO clean_checks
SELECT '40_experiment', 'one row per assigned customer, with a group and a city', count(*),
       abs(count(*) - (SELECT count(*) FROM raw_experiment_assignment)) + count(*) - count(DISTINCT customer_id)
         + count(*) FILTER (WHERE city IS NULL OR experiment_group NOT IN ('free_delivery', 'control'))
FROM experiment_users;
INSERT INTO clean_checks
SELECT '40_experiment', 'orders per customer add up to all delivered orders', (SELECT count(*) FROM order_margin),
       abs(sum(pre_orders + day_orders + night_orders) - (SELECT count(*) FROM order_margin))
FROM experiment_users;
INSERT INTO clean_checks
SELECT '40_experiment', 'the 8 weekly night counts add up to the total', sum(night_orders),
       abs(sum(night_week_1 + night_week_2 + night_week_3 + night_week_4
             + night_week_5 + night_week_6 + night_week_7 + night_week_8) - sum(night_orders))
FROM experiment_users;
