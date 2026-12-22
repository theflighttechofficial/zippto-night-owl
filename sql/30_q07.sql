-- What: the city with the lowest contribution margin per night order since launch.
-- Why: shows where night delivery loses the most on each order.
-- Edge case: each city pays for all its own store-nights, including nights without orders.
SELECT m.city AS part, (sum(m.margin_before_store) - any_value(s.store_cost)) / count(*) AS value, 'INR' AS unit
FROM order_margin m
JOIN (SELECT city, sum(store_night_cost) AS store_cost FROM store_nights GROUP BY city) s USING (city)
WHERE m.is_night AND m.since_launch
GROUP BY m.city
ORDER BY value
LIMIT 1;
