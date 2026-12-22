-- What: percentage of delivered orders since launch where delivered minutes <= promised minutes, night and day.
-- Why: shows if the delivery promise is kept at night.
-- Edge case: an order delivered exactly on the promised minute counts as on time.
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS part,
       100.0 * count(*) FILTER (WHERE on_time) / count(*) AS value, '%' AS unit
FROM orders_delivered
WHERE since_launch
GROUP BY is_night
ORDER BY is_night DESC;
