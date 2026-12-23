-- What: orders and margin for every hour band since launch, all cities together.
-- Why: the report needs one margin per hour band; margin_by_band_city splits it by city.
-- Edge case: built from margin_by_band_city, so band 04-06 keeps 0 orders and empty per-order values.

CREATE OR REPLACE TABLE margin_by_band AS
SELECT hour_band, sum(orders) AS orders,
       round(sum(margin_before_store_total), 6)                                        AS margin_before_store_total,
       round(sum(store_cost_total), 6)                                                 AS store_cost_total,
       round(sum(contribution_margin_total), 6)                                        AS contribution_margin_total,
       round(sum(margin_before_store_total) / nullif(sum(orders), 0), 6)               AS margin_before_store_per_order,
       round(sum(contribution_margin_total) / nullif(sum(orders), 0), 6)               AS contribution_margin_per_order
FROM margin_by_band_city
GROUP BY hour_band;

INSERT INTO clean_checks
SELECT '26_margin_by_band', 'band orders add up to all delivered orders since launch', sum(orders),
       abs(sum(orders) - (SELECT count(*) FROM order_margin WHERE since_launch))
FROM margin_by_band;
