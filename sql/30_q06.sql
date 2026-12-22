-- What: net revenue minus rider, packaging and night store cost, per delivered order since launch, night and day.
-- Why: this is the main question: does a night order make or lose money?
-- Edge case: the store cost is summed over all store-nights, so nights without orders are paid for too.
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS part,
       (sum(margin_before_store)
          - CASE WHEN is_night THEN (SELECT sum(store_night_cost) FROM store_nights) ELSE 0 END) / count(*) AS value,
       'INR' AS unit
FROM order_margin
WHERE since_launch
GROUP BY is_night
ORDER BY is_night DESC;
