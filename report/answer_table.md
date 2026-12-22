# Answers to the 12 questions

Written by `python -m pipeline.build`. Do not edit by hand. Full-precision values are in
`outputs/answers.csv`; numbers are rounded here for reading only.

| # | Question | Answer | Definition used |
|---|---|---|---|
| Q1 | How many **delivered orders** are there after cleaning (all 16 weeks)? | 316,981 orders | number of delivered orders after cleaning, all 16 weeks. |
| Q2 | What is the **net GMV** (GMV minus refunds) by city since launch? Rank the cities. | Bengaluru: 32,123,771.74 INR<br>Mumbai: 29,164,027.49 INR<br>Gurugram: 17,017,372.66 INR<br>Hyderabad: 16,815,852.52 INR | GMV minus refunds by city since launch, highest first. |
| Q3 | What **share of orders** since launch are night orders (%)? | night: 16.89 % | night orders as a percentage of all delivered orders since launch. |
| Q4 | What is the **average order value** (GMV) of night orders and of day orders since launch? | night: 475.08 INR<br>day: 575.30 INR | average GMV per delivered order since launch, night and day. |
| Q5 | What is the **on-time %** (delivered within the promised minutes) for night and for day orders since launch? | night: 80.31 %<br>day: 66.58 % | percentage of delivered orders since launch where delivered minutes <= promised minutes, night and day. |
| Q6 | What is the **contribution margin per order** for night and for day orders since launch (net revenue after discounts, minus rider cost, packaging and night store cost, including store-nights with no orders)? | night: -21.52 INR<br>day: 97.17 INR | net revenue minus rider, packaging and night store cost, per delivered order since launch, night and day. |
| Q7 | Which **city** has the most negative contribution margin per night order? | Hyderabad: -52.14 INR | the city with the lowest contribution margin per night order since launch. |
| Q8 | What is the **night repeat rate**: of customers with at least one night order since launch, what % placed 2 or more? | night: 85.72 % | of customers with at least 1 delivered night order since launch, the percentage with 2 or more. |
| Q9 | What is the **refund rate** (refunded GMV as % of GMV) for night and for day orders since launch? | night: 2.72 %<br>day: 1.81 % | refunded GMV as a percentage of GMV since launch, night and day. |
| Q10 | How many **duplicate order rows** did you remove? | 3,702 rows | raw order rows beyond the first for each order_id. |
| Q11 | How many **raw rows** have timestamps stamped in UTC? | 102,224 rows | raw order rows stamped in UTC, which are the rows from legacy_pos. |
| Q12 | Experiment: how many **night orders per assigned user** did the free-delivery group and the control group place since launch, and what is the % lift? | free_delivery: 0.7467 orders per user<br>control: 0.6501 orders per user<br>lift: 14.85 % | delivered night orders since launch divided by all assigned users, per group, and the % lift of free delivery. |

# Queries and footnotes

## Q1

`sql/30_q01.sql`

```sql
-- What: number of delivered orders after cleaning, all 16 weeks.
-- Why: this is the base every other answer is built on.
-- Edge case: refunded orders were delivered, so they count; cancelled orders do not.
SELECT 'all' AS part, count(*) AS value, 'orders' AS unit
FROM orders_delivered;
```

## Q2

`sql/30_q02.sql`

```sql
-- What: GMV minus refunds by city since launch, highest first.
-- Why: ranks the cities by the sales value that was kept.
-- Edge case: a refund follows its original order, so a refund paid after launch for an earlier order is left out.
SELECT city AS part, sum(gmv - refund_amt) AS value, 'INR' AS unit
FROM orders_delivered
WHERE since_launch
GROUP BY city
ORDER BY value DESC;
```

## Q3

`sql/30_q03.sql`

```sql
-- What: night orders as a percentage of all delivered orders since launch.
-- Why: shows how big the night business is.
-- Edge case: weeks before launch had no night delivery, so including them would make the share too low.
SELECT 'night' AS part, 100.0 * count(*) FILTER (WHERE is_night) / count(*) AS value, '%' AS unit
FROM orders_delivered
WHERE since_launch;
```

## Q4

`sql/30_q04.sql`

```sql
-- What: average GMV per delivered order since launch, night and day.
-- Why: a smaller basket earns less goods margin to pay for the same rider trip.
-- Edge case: this is GMV before discounts and refunds, as the question defines it.
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS part, sum(gmv) / count(*) AS value, 'INR' AS unit
FROM orders_delivered
WHERE since_launch
GROUP BY is_night
ORDER BY is_night DESC;
```

## Q5

`sql/30_q05.sql`

```sql
-- What: percentage of delivered orders since launch where delivered minutes <= promised minutes, night and day.
-- Why: shows if the delivery promise is kept at night.
-- Edge case: an order delivered exactly on the promised minute counts as on time.
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS part,
       100.0 * count(*) FILTER (WHERE on_time) / count(*) AS value, '%' AS unit
FROM orders_delivered
WHERE since_launch
GROUP BY is_night
ORDER BY is_night DESC;
```

Alternative, not the answer (on time only if delivered strictly under the promised minutes): night: 71.66 %, day: 55.62 %

Alternative, not the answer (night and day both measured against the day promise): night: 28.35 %, day: 66.58 %

## Q6

`sql/30_q06.sql`

```sql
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
```

Note: Refunds are not part of this margin definition. outputs/margin_sensitivity.csv shows the margin with refunds subtracted.

## Q7

`sql/30_q07.sql`

```sql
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
```

Alternative, not the answer (total night loss of the city instead of loss per order): Gurugram: -265,379.95 INR

## Q8

`sql/30_q08.sql`

```sql
-- What: of customers with at least 1 delivered night order since launch, the percentage with 2 or more.
-- Why: shows if people come back to night delivery after trying it.
-- Edge case: two orders in the same night count as a repeat, because the question counts orders, not nights.
SELECT 'night' AS part, 100.0 * count(*) FILTER (WHERE night_orders >= 2) / count(*) AS value, '%' AS unit
FROM (
    SELECT customer_id, count(*) AS night_orders
    FROM orders_delivered
    WHERE is_night AND since_launch
    GROUP BY customer_id
);
```

Alternative, not the answer (ordered on 2 or more different nights, instead of 2 or more orders): night: 85.33 %

## Q9

`sql/30_q09.sql`

```sql
-- What: refunded GMV as a percentage of GMV since launch, night and day.
-- Why: shows if night orders go wrong more often or for more money.
-- Edge case: a refund is counted at the time of its original order, not at the time it was paid back.
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS part,
       100.0 * sum(refund_amt) / sum(gmv) AS value, '%' AS unit
FROM orders_delivered
WHERE since_launch
GROUP BY is_night
ORDER BY is_night DESC;
```

Alternative, not the answer (share of orders with a refund, instead of refunded GMV): night: 4.62 %, day: 2.99 %

Alternative, not the answer (refunds placed by their own time, instead of the time of the order): night: 3.71 %, day: 1.66 %

## Q10

`sql/30_q10.sql`

```sql
-- What: raw order rows beyond the first for each order_id.
-- Why: this is how many duplicate rows the cleaning removed.
-- Edge case: counted on all raw rows, so duplicate copies of test orders and refunds are included.
SELECT 'all' AS part, count(*) - count(DISTINCT order_id) AS value, 'rows' AS unit
FROM raw_orders;
```

Alternative, not the answer (test orders removed before counting duplicates): 3,685 rows

## Q11

`sql/30_q11.sql`

```sql
-- What: raw order rows stamped in UTC, which are the rows from legacy_pos.
-- Why: these are the rows that needed 5 h 30 min added.
-- Edge case: counted on raw rows, before duplicates and test orders are removed.
SELECT 'all' AS part, count(*) AS value, 'rows' AS unit
FROM raw_orders
WHERE source_system = 'legacy_pos';
```

## Q12

`sql/30_q12.sql`

```sql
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
```

Note: The lift is computed from the unrounded values, so it can differ slightly from the rounded ones shown.

Alternative, not the answer (only users who ordered at night, instead of all assigned users): free_delivery: 3.4685 orders per user, control: 3.0703 orders per user, lift: 12.97 %
