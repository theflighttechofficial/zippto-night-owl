-- What: refunded GMV as a percentage of GMV since launch, night and day.
-- Why: shows if night orders go wrong more often or for more money.
-- Edge case: a refund is counted at the time of its original order, not at the time it was paid back.
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS part,
       100.0 * sum(refund_amt) / sum(gmv) AS value, '%' AS unit
FROM orders_delivered
WHERE since_launch
GROUP BY is_night
ORDER BY is_night DESC;
