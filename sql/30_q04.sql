-- What: average GMV per delivered order since launch, night and day.
-- Why: a smaller basket earns less goods margin to pay for the same rider trip.
-- Edge case: this is GMV before discounts and refunds, as the question defines it.
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS part, sum(gmv) / count(*) AS value, 'INR' AS unit
FROM orders_delivered
WHERE since_launch
GROUP BY is_night
ORDER BY is_night DESC;
