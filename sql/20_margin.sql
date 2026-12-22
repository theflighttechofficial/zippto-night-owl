-- What: margin before store cost for every delivered order, all 16 weeks, one column per step.
-- Why: keeping each step as its own column shows where the money goes, not only the final number.
-- Edge case: rider cost is looked up by the IST hour; an hour missing from the cost file stops the build.

-- Every cost comes from the two cost files. DECIMAL keeps the sums exact.
CREATE OR REPLACE TABLE costs AS
SELECT try_cast(gross_margin_on_goods AS DECIMAL(6, 4))                    AS goods_margin_rate,
       try_cast(packaging_cost_per_order AS DECIMAL(10, 2))                AS packaging_cost,
       try_cast(night_store_cost_per_store_per_night_inr AS DECIMAL(10, 2)) AS store_night_cost
FROM raw_cost_sheet;

CREATE OR REPLACE TABLE rider_costs AS
SELECT try_cast(hour AS INTEGER) AS hour_ist, try_cast(rider_cost_per_order AS DECIMAL(10, 2)) AS rider_cost
FROM raw_cost_rider_by_hour;

-- last_hour is included: band 00-04 is 00:00:00 to 03:59:59.
CREATE OR REPLACE TABLE hour_bands (hour_band VARCHAR, first_hour INTEGER, last_hour INTEGER);
INSERT INTO hour_bands VALUES ('00-04', 0, 3), ('04-06', 4, 5), ('06-12', 6, 11),
                              ('12-17', 12, 16), ('17-22', 17, 21), ('22-24', 22, 23);

CREATE OR REPLACE TABLE margin_steps AS
SELECT o.order_id, o.city, o.store_id, o.customer_id, o.ts_ist, o.hour_ist,
       date_diff('day', DATE '2026-08-03', CAST(o.ts_ist AS DATE)) // 7 + 1 AS week_no,
       b.hour_band, o.is_night, o.since_launch, e.experiment_group,
       o.gmv, o.discount, o.refund_amt,
       c.goods_margin_rate * (o.gmv - o.discount)                  AS goods_margin,
       o.delivery_fee,
       goods_margin + o.delivery_fee                               AS net_revenue,
       r.rider_cost,
       c.packaging_cost,
       net_revenue - r.rider_cost - c.packaging_cost               AS margin_before_store
FROM orders_delivered o
CROSS JOIN costs c
LEFT JOIN rider_costs r ON r.hour_ist = o.hour_ist
LEFT JOIN hour_bands b ON o.hour_ist BETWEEN b.first_hour AND b.last_hour
LEFT JOIN raw_experiment_assignment e ON e.customer_id = o.customer_id;

INSERT INTO clean_checks
SELECT '20_margin', 'rider cost file has each hour 0 to 23 once', count(*),
       abs(count(*) - 24) + 24 - count(DISTINCT hour_ist) FILTER (WHERE hour_ist BETWEEN 0 AND 23 AND rider_cost IS NOT NULL)
FROM rider_costs;
INSERT INTO clean_checks
SELECT '20_margin', 'one margin row per delivered order', (SELECT count(*) FROM orders_delivered),
       abs(count(*) - (SELECT count(*) FROM orders_delivered)) + count(*) - count(DISTINCT order_id)
FROM margin_steps;
INSERT INTO clean_checks
SELECT '20_margin', 'every order has a margin, an hour band, an experiment group and a week from 1 to 16', count(*),
       count(*) FILTER (WHERE margin_before_store IS NULL OR hour_band IS NULL OR experiment_group IS NULL
                           OR week_no NOT BETWEEN 1 AND 16)
FROM margin_steps;
