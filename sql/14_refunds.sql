-- What: moves refund rows into their own table, keyed on the original order_id, with a positive refund_amt.
-- Why: a refund is not an order; it belongs to the order that caused it and takes that order's time.
-- Edge case: a refund is logged later than its order, so its own time can be on the other side of night/day.

CREATE OR REPLACE TABLE refunds AS
SELECT regexp_replace(order_id, '-R$', '') AS order_id,
       order_id                            AS refund_id,
       -try_cast(gmv AS DECIMAL(10, 2))    AS refund_amt,
       ts_ist                              AS refund_ts_ist
FROM orders_real
WHERE status = 'REFUNDED';

CREATE OR REPLACE TABLE orders_only AS
SELECT * FROM orders_real WHERE status <> 'REFUNDED';

INSERT INTO dq_log
SELECT '14_refunds', 'refund row mixed in with orders', 'move to the refunds table, linked to the original order_id',
       (SELECT count(*) FROM orders_real),
       (SELECT count(*) FROM refunds),
       (SELECT count(*) FROM orders_only);

INSERT INTO clean_checks
SELECT '14_refunds', 'REFUNDED status, -R id and negative gmv always go together', count(*),
       count(*) FILTER (WHERE (status = 'REFUNDED') IS DISTINCT FROM (order_id LIKE '%-R')
                           OR (status = 'REFUNDED') IS DISTINCT FROM (try_cast(gmv AS DECIMAL(10, 2)) < 0))
FROM orders_real;
INSERT INTO clean_checks
SELECT '14_refunds', 'at most one refund per order', count(*), count(*) - count(DISTINCT order_id)
FROM refunds;
INSERT INTO clean_checks
SELECT '14_refunds', 'every refund has a delivered original order', count(*),
       count(*) FILTER (WHERE o.status IS DISTINCT FROM 'DELIVERED')
FROM refunds r LEFT JOIN orders_only o USING (order_id);
INSERT INTO clean_checks
SELECT '14_refunds', 'no refund is above the gmv of its order', count(*),
       count(*) FILTER (WHERE (r.refund_amt <= try_cast(o.gmv AS DECIMAL(10, 2))) IS DISTINCT FROM true)
FROM refunds r LEFT JOIN orders_only o USING (order_id);

-- How many refunds would land in the wrong bucket if we used the refund's own time.
CREATE OR REPLACE TEMP TABLE refund_flips AS
SELECT hour(o.ts_ist) < 4 AS order_is_night, hour(r.refund_ts_ist) < 4 AS refund_is_night
FROM refunds r JOIN orders_only o USING (order_id);

INSERT INTO clean_counts
SELECT '14_refunds', 'refunds of day orders that would move into night', count(*)
FROM refund_flips WHERE NOT order_is_night AND refund_is_night;
INSERT INTO clean_counts
SELECT '14_refunds', 'refunds of night orders that would move into day', count(*)
FROM refund_flips WHERE order_is_night AND NOT refund_is_night;
