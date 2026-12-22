-- What: the one table every question uses: delivered orders with typed numbers, time flags and refund_amt.
-- Why: one shared base means night, since_launch and on_time are defined once, not in 12 places.
-- Edge case: amounts are DECIMAL, not DOUBLE, so sums are exact; a value that does not convert stops the build.

CREATE OR REPLACE TABLE orders_delivered AS
SELECT o.order_id, o.customer_id, o.store_id, o.rider_id, o.city, o.source_system,
       o.ts_ist,
       hour(o.ts_ist)                               AS hour_ist,
       hour(o.ts_ist) < 4                           AS is_night,
       o.ts_ist >= TIMESTAMP '2026-09-28 00:00:00'  AS since_launch,
       try_cast(o.gmv AS DECIMAL(10, 2))            AS gmv,
       try_cast(o.discount AS DECIMAL(10, 2))       AS discount,
       try_cast(o.delivery_fee AS DECIMAL(10, 2))   AS delivery_fee,
       o.promo_code,
       try_cast(o.promised_minutes AS DOUBLE)       AS promised_minutes,
       try_cast(o.delivered_minutes AS DOUBLE)      AS delivered_minutes,
       try_cast(o.delivered_minutes AS DOUBLE) <= try_cast(o.promised_minutes AS DOUBLE) AS on_time,
       coalesce(r.refund_amt, 0)                    AS refund_amt
FROM orders_only o
LEFT JOIN refunds r USING (order_id)
WHERE o.status = 'DELIVERED'
ORDER BY o.order_id;

INSERT INTO dq_log
SELECT '15_orders_delivered', 'cancelled order', 'keep only status DELIVERED',
       (SELECT count(*) FROM orders_only),
       (SELECT count(*) FROM orders_only WHERE status = 'CANCELLED'),
       (SELECT count(*) FROM orders_delivered);

INSERT INTO clean_counts
SELECT '15_orders_delivered', 'cancelled orders: raw rows', count(*) FROM raw_orders WHERE status = 'CANCELLED';
INSERT INTO clean_counts
SELECT '15_orders_delivered', 'cancelled orders: after removing duplicates', count(*) FROM orders_dedup WHERE status = 'CANCELLED';
INSERT INTO clean_counts
SELECT '15_orders_delivered', 'cancelled orders: after removing test orders', count(*) FROM orders_real WHERE status = 'CANCELLED';

INSERT INTO clean_checks
SELECT '15_orders_delivered', 'every number converts', count(*),
       count(*) FILTER (WHERE gmv IS NULL OR discount IS NULL OR delivery_fee IS NULL
                           OR promised_minutes IS NULL OR delivered_minutes IS NULL OR refund_amt IS NULL)
FROM orders_delivered;
INSERT INTO clean_checks
SELECT '15_orders_delivered', 'no paise lost: amounts have at most 2 decimals', count(*),
       count(*) FILTER (WHERE NOT regexp_full_match(gmv, '-?\d+(\.\d{1,2})?')
                           OR NOT regexp_full_match(discount, '-?\d+(\.\d{1,2})?')
                           OR NOT regexp_full_match(delivery_fee, '-?\d+(\.\d{1,2})?'))
FROM orders_real;
INSERT INTO clean_checks
SELECT '15_orders_delivered', 'refund_amt total equals the refunds table', (SELECT count(*) FROM refunds),
       CASE WHEN (SELECT sum(refund_amt) FROM orders_delivered) = (SELECT sum(refund_amt) FROM refunds) THEN 0 ELSE 1 END;
