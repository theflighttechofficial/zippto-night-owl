-- What: night orders as a percentage of all delivered orders since launch.
-- Why: shows how big the night business is.
-- Edge case: weeks before launch had no night delivery, so including them would make the share too low.
SELECT 'night' AS part, 100.0 * count(*) FILTER (WHERE is_night) / count(*) AS value, '%' AS unit
FROM orders_delivered
WHERE since_launch;
