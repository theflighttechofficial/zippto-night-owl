-- What: GMV minus refunds by city since launch, highest first.
-- Why: ranks the cities by the sales value that was kept.
-- Edge case: a refund follows its original order, so a refund paid after launch for an earlier order is left out.
SELECT city AS part, sum(gmv - refund_amt) AS value, 'INR' AS unit
FROM orders_delivered
WHERE since_launch
GROUP BY city
ORDER BY value DESC;
