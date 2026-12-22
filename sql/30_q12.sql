-- What: delivered night orders since launch divided by all assigned users, per group, and the % lift of free delivery.
-- Why: dividing by everyone who was assigned keeps the two groups comparable.
-- Edge case: users with no night order stay in as zero, because the join starts from the assignment list.
WITH per_group AS (
    SELECT e.experiment_group, count(o.order_id) / count(DISTINCT e.customer_id) AS orders_per_user
    FROM raw_experiment_assignment e
    LEFT JOIN orders_delivered o ON o.customer_id = e.customer_id AND o.is_night AND o.since_launch
    GROUP BY e.experiment_group
),
both_groups AS (
    SELECT max(orders_per_user) FILTER (WHERE experiment_group = 'free_delivery') AS free_delivery,
           max(orders_per_user) FILTER (WHERE experiment_group = 'control')       AS control
    FROM per_group
)
SELECT 'free_delivery' AS part, free_delivery AS value, 'orders per user' AS unit FROM both_groups
UNION ALL SELECT 'control', control, 'orders per user' FROM both_groups
UNION ALL SELECT 'lift', 100.0 * (free_delivery - control) / control, '%' FROM both_groups;
