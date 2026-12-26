# M6. CFO memo: should Zippto keep night delivery?

From Varun, December 2026. Every number comes from the queries in the repo; the full report follows.

## Who is right

**The CFO is right: night orders lose money today.** After the night store cost a night order loses ₹21.52, while a day order makes ₹97.17. A night store needs 47.2 orders per store-night to break even and gets 32.7. **Growth's habit is not shown.** Free delivery raised night orders per customer by 36.57% in week 1, but by week 8 the lift was −0.03% (95% CI −7.50% to 7.44%): it faded.

## My decision

> Bring back the ₹25 night fee in all four cities. Free delivery got us about 15% more night orders, but it needed 66% just to pay for itself. Keep nights running in Bengaluru, which should make money once everyone pays, and in Mumbai, which is too close to call. Gurugram and Hyderabad don't get enough orders per store, so run two night stores in each instead of four for 8 weeks, and raise the fee there to about ₹40 if they still fall short. I'd also test free delivery on orders above ₹600 for a random half of customers in Bengaluru and Mumbai, since an order that size can cover its own delivery.

## Evidence

1. **The night store cost and too few orders make the loss.** A night order earns ₹48.71 before the store, but the store costs ₹70.23 per night order, and no city reaches break-even. If everyone paid ₹25, profit per store-night would be ₹336.74 (95% CI ₹189.44 to ₹484.05) in Bengaluru, −₹27.17 (95% CI −₹164.73 to ₹110.39) in Mumbai, −₹1,011.17 in Gurugram and −₹941.39 in Hyderabad.
2. **Free delivery did not pay in any city.** It raised night orders per customer by 14.85% (95% CI 10.08% to 19.87%), but needed 66.37%. City by city (exploratory), the highest upper limit, 34.24% in Gurugram, is far below the smallest need, 61.14% in Bengaluru, and night margin per customer fell in all four cities.
3. **Two stores help Gurugram and Hyderabad more than a big fee.** Paying customers would give them 21.1 and 21.5 night orders per store-night, against 37.7 and 36.3 needed. With 2 stores they still break even after losing 10.77% and 15.35% of those orders at ₹25, or 28.36% and 31.57% at ₹40. A ₹75 fee with four stores leaves room to lose only 1.87% and 5.43%.

## Risks

- **The fee scenario is not measured.** It assumes every customer would order like the control group, who paid the fee. Customers used to free delivery may order less.
- **Mumbai is too close to call:** −₹27.17 (95% CI −₹164.73 to ₹110.39) per store-night. It needs 37.1 night orders per store-night and would get 36.7.
- **Two stores may deliver slower or lose customers.** Riders travel further, and the numbers above assume the orders of the closed stores move to the open ones.
- **The ₹600 offer is unproven and needs a new random split.** Nothing in this data shows that it brings more large orders, and half the customers already had free delivery.

## What to measure next, and the number that would change the decision

- **Gurugram and Hyderabad, 2 stores:** fee-paid night orders every week. If they fall by more than 10.77% and 15.35%, raise the fee to ₹40. If they fall by more than 28.36% and 31.57% even then, 2 stores do not pay there either.
- **Bengaluru and Mumbai:** night orders per store-night every week once the fee is back. Below 37.2 in Bengaluru and 37.1 in Mumbai, nights there lose money.
- **₹600 offer:** it must raise qualifying orders by 22.66% in Bengaluru and 22.79% in Mumbai; a smaller lift means it does not pay. The test can detect 14.93% and 15.78%, and costs at most ₹25,844.53 and ₹22,663.45 over 8 weeks.
<!-- page break -->
# Zippto Night Owl: are late-night orders making or losing money?

Report for India AI Open, Round 2. Every number is read from `outputs/*.csv`, which `python -m pipeline.build` writes from the raw data. Each rebuild gives identical data: the same rows and values.

## M1. Data quality

**Answer: the raw file has 340,249 rows; after cleaning, 316,981 delivered orders remain.** Every step is logged in `outputs/dq_log.csv`, and all 23 checks of the cleaning and margin steps found 0 problems.

| Step | Issue | Fix | Rows before | Affected | Rows after |
|---|---|---|---|---|---|
| 10_timestamps | legacy_pos timestamps are in UTC | add 5 h 30 min to legacy_pos rows, keep app rows as they are | 340,249 | 102,224 | 340,249 |
| 11_city | city is not spelled as one of the 4 names | trim, lower-case, then look up in city_map | 340,249 | 102,359 | 340,249 |
| 12_dedupe | exact copy: every column is the same | keep one row per order_id | 340,249 | 1,133 | 339,116 |
| 12_dedupe | copy with the same order_id but different text in some column | keep the first row by source_system, created_at, city_raw | 339,116 | 2,569 | 336,547 |
| 13_test_orders | test order | remove rows where is_test is True | 336,547 | 900 | 335,647 |
| 14_refunds | refund row mixed in with orders | move to the refunds table, linked to the original order_id | 335,647 | 10,005 | 325,642 |
| 15_orders_delivered | cancelled order | keep only status DELIVERED | 325,642 | 8,661 | 316,981 |

### Proofs

- **Duplicates:** 1,133 exact copies and 2,569 copies that differ only in raw text were removed. Across 336,547 order_ids, the copies agree on every other column (0 problems), so the copy kept changes no number.
- **Refund time:** each refund takes the time of its original order. With the refund's own time, 2,946 refunds of day orders would move into night and 1,357 refunds of night orders into day, and the night refund rate would read 3.71% instead of 2.72%.
- **UTC:** 102,224 legacy_pos rows were in UTC. Without the fix, 8,769 night orders would count as day and 3,302 day orders as night. The 1,547 orders logged by both systems get one IST time (0 problems).

### What was checked and found clean

| Step | Check | Rows checked | Problems |
|---|---|---|---|
| 10_timestamps | every created_at parses | 340,249 | 0 |
| 10_timestamps | ts_ist is a plain TIMESTAMP | 340,249 | 0 |
| 10_timestamps | order_ids logged by both systems have one ts_ist | 1,547 | 0 |
| 11_city | every spelling is in city_map | 340,249 | 0 |
| 11_city | city matches the city of the store | 340,249 | 0 |
| 12_dedupe | one row for every order_id in the raw data | 336,547 | 0 |
| 12_dedupe | copies agree on every column except the 3 raw text ones | 336,547 | 0 |
| 13_test_orders | is_test agrees with order_id starting with T | 340,249 | 0 |
| 13_test_orders | is_test agrees with customer C_TEST_QA | 340,249 | 0 |
| 13_test_orders | is_test agrees with gmv = 1 | 340,249 | 0 |
| 14_refunds | REFUNDED status, -R id and negative gmv always go together | 335,647 | 0 |
| 14_refunds | at most one refund per order | 10,005 | 0 |
| 14_refunds | every refund has a delivered original order | 10,005 | 0 |
| 14_refunds | no refund is above the gmv of its order | 10,005 | 0 |
| 15_orders_delivered | every number converts | 316,981 | 0 |
| 15_orders_delivered | no paise lost: amounts have at most 2 decimals | 335,647 | 0 |
| 15_orders_delivered | refund_amt total equals the refunds table | 10,005 | 0 |
| 20_margin | rider cost file has each hour 0 to 23 once | 24 | 0 |
| 20_margin | one margin row per delivered order | 316,981 | 0 |
| 20_margin | every order has a margin, an hour band, an experiment group and a week from 1 to 16 | 316,981 | 0 |
| 21_night_store_cost | every night order belongs to a store-night in the calendar | 29,343 | 0 |
| 21_night_store_cost | allocated plus unallocated cost equals the full store cost | 896 | 0 |
| 26_margin_by_band | band orders add up to all delivered orders since launch | 173,726 | 0 |
<!-- page break -->
## M2. Unit economics

**Answer: no, night orders are not margin-positive.** Since launch a night order loses −₹21.52 after the night store cost, while a day order makes ₹97.17. Before the store cost a night order still makes ₹48.71, but the night store costs ₹70.23 per night order. Over the 8 weeks the 29,343 night orders lost ₹631,513.43 together.

Contribution margin = 22% of (GMV minus discount) + delivery fee − rider cost for the hour − ₹7 packaging − the night order's share of its store-night cost (₹2,300 per store per night, spread over that night's orders).

![What one night order and one day order earn and cost, in ₹ per order](figures/waterfall.svg)

| Step | Night order | Day order |
|---|---|---|
| gmv | ₹475.08 | ₹575.30 |
| discount | −₹10.84 | −₹11.73 |
| cost of goods | −₹362.10 | −₹439.59 |
| goods margin | ₹102.13 | ₹123.99 |
| delivery fee | ₹11.58 | ₹15.00 |
| net revenue | ₹113.71 | ₹138.99 |
| rider cost | −₹58.00 | −₹34.81 |
| packaging cost | −₹7.00 | −₹7.00 |
| margin before store | ₹48.71 | ₹97.17 |
| night store cost | −₹70.23 | ₹0.00 |
| contribution margin | −₹21.52 | ₹97.17 |

### Are night orders margin-positive?

Before the night store cost, yes: ₹48.71 per night order. After it, no: −₹21.52. The same holds in every city.

| City | Before store cost, per night order | After store cost, per night order |
|---|---|---|
| Bengaluru | ₹49.39 | −₹1.77 |
| Gurugram | ₹47.68 | −₹50.65 |
| Hyderabad | ₹49.65 | −₹52.14 |
| Mumbai | ₹48.01 | −₹9.41 |
| All cities | ₹48.71 | −₹21.52 |

<!-- page break -->
### Margin by hour band and city

The loss sits in the night band only: every day band makes money in every city.

![Contribution margin per order by hour band, all cities, since launch](figures/margin_by_band.svg)

| Hour band | Bengaluru | Gurugram | Hyderabad | Mumbai |
|---|---|---|---|---|
| 00–04 | −₹1.77 | −₹50.65 | −₹52.14 | −₹9.41 |
| 04–06 | no orders | no orders | no orders | no orders |
| 06–12 | ₹97.70 | ₹98.12 | ₹96.94 | ₹97.62 |
| 12–17 | ₹99.50 | ₹99.33 | ₹98.11 | ₹98.39 |
| 17–22 | ₹96.97 | ₹98.04 | ₹97.99 | ₹97.74 |
| 22–24 | ₹88.85 | ₹90.26 | ₹91.37 | ₹90.41 |

![Contribution margin per night order by city, since launch](figures/margin_by_city.svg)

### Break-even

A night store breaks even at 47.2 orders per store-night; it gets 32.7. No city reaches its break-even.

| City | Store-nights | Night orders | Margin before store per order | Break-even orders per store-night | Actual orders per store-night | Gap |
|---|---|---|---|---|---|---|
| Bengaluru | 224 | 10,070 | ₹49.39 | 46.6 | 45.0 | −1.6 |
| Gurugram | 224 | 5,239 | ₹47.68 | 48.2 | 23.4 | −24.8 |
| Hyderabad | 224 | 5,061 | ₹49.65 | 46.3 | 22.6 | −23.7 |
| Mumbai | 224 | 8,973 | ₹48.01 | 47.9 | 40.1 | −7.9 |
| All cities | 896 | 29,343 | ₹48.71 | 47.2 | 32.7 | −14.5 |

### Refund sensitivity

Refunds are left out of the main margin, as question 6 defines it. Night loses money under all three ways of counting them.

| Refunds | Night contribution margin per order | Day contribution margin per order |
|---|---|---|
| main: refunds not subtracted | −₹21.52 | ₹97.17 |
| minus the goods margin rate x refund | −₹24.36 | ₹94.88 |
| minus the full refund | −₹34.44 | ₹86.76 |
<!-- page break -->
## M3. The 12 answers

**Answer: there are 316,981 delivered orders after cleaning, and a night order since launch loses ₹21.52.** Each answer comes from one query in `sql/`. Each question number links to its query on GitHub, and all 12 queries are printed in Appendix A.

| # | Question | Answer | Definition used |
|---|---|---|---|
| [Q1](https://github.com/theflighttechofficial/zippto-night-owl/blob/main/sql/30_q01.sql) | How many **delivered orders** are there after cleaning (all 16 weeks)? | 316,981 orders | number of delivered orders after cleaning, all 16 weeks. |
| [Q2](https://github.com/theflighttechofficial/zippto-night-owl/blob/main/sql/30_q02.sql) | What is the **net GMV** (GMV minus refunds) by city since launch? Rank the cities. | Bengaluru: ₹32,123,771.74<br>Mumbai: ₹29,164,027.49<br>Gurugram: ₹17,017,372.66<br>Hyderabad: ₹16,815,852.52 | GMV minus refunds by city since launch, highest first. |
| [Q3](https://github.com/theflighttechofficial/zippto-night-owl/blob/main/sql/30_q03.sql) | What **share of orders** since launch are night orders (%)? | night: 16.89% | night orders as a percentage of all delivered orders since launch. |
| [Q4](https://github.com/theflighttechofficial/zippto-night-owl/blob/main/sql/30_q04.sql) | What is the **average order value** (GMV) of night orders and of day orders since launch? | night: ₹475.08<br>day: ₹575.30 | average GMV per delivered order since launch, night and day. |
| [Q5](https://github.com/theflighttechofficial/zippto-night-owl/blob/main/sql/30_q05.sql) | What is the **on-time %** (delivered within the promised minutes) for night and for day orders since launch? | night: 80.31%<br>day: 66.58% | percentage of delivered orders since launch where delivered minutes <= promised minutes, night and day. |
| [Q6](https://github.com/theflighttechofficial/zippto-night-owl/blob/main/sql/30_q06.sql) | What is the **contribution margin per order** for night and for day orders since launch (net revenue after discounts, minus rider cost, packaging and night store cost, including store-nights with no orders)? | night: −₹21.52<br>day: ₹97.17 | net revenue minus rider, packaging and night store cost, per delivered order since launch, night and day. |
| [Q7](https://github.com/theflighttechofficial/zippto-night-owl/blob/main/sql/30_q07.sql) | Which **city** has the most negative contribution margin per night order? | Hyderabad: −₹52.14 | the city with the lowest contribution margin per night order since launch. |
| [Q8](https://github.com/theflighttechofficial/zippto-night-owl/blob/main/sql/30_q08.sql) | What is the **night repeat rate**: of customers with at least one night order since launch, what % placed 2 or more? | night: 85.72% | of customers with at least 1 delivered night order since launch, the percentage with 2 or more. |
| [Q9](https://github.com/theflighttechofficial/zippto-night-owl/blob/main/sql/30_q09.sql) | What is the **refund rate** (refunded GMV as % of GMV) for night and for day orders since launch? | night: 2.72%<br>day: 1.81% | refunded GMV as a percentage of GMV since launch, night and day. |
| [Q10](https://github.com/theflighttechofficial/zippto-night-owl/blob/main/sql/30_q10.sql) | How many **duplicate order rows** did you remove? | 3,702 rows | raw order rows beyond the first for each order_id. |
| [Q11](https://github.com/theflighttechofficial/zippto-night-owl/blob/main/sql/30_q11.sql) | How many **raw rows** have timestamps stamped in UTC? | 102,224 rows | raw order rows stamped in UTC, which are the rows from legacy_pos. |
| [Q12](https://github.com/theflighttechofficial/zippto-night-owl/blob/main/sql/30_q12.sql) | Experiment: how many **night orders per assigned user** did the free-delivery group and the control group place since launch, and what is the % lift? | free_delivery: 0.7467 orders per user<br>control: 0.6501 orders per user<br>lift: 14.85% | delivered night orders since launch divided by all assigned users, per group, and the % lift of free delivery. |

### Footnotes

- **Q5, alternative, not the answer** (on time only if delivered strictly under the promised minutes): night: 71.66%, day: 55.62%
- **Q5, alternative, not the answer** (night and day both measured against the day promise): night: 28.35%, day: 66.58%
- **Q6:** Refunds are not part of this margin definition. outputs/margin_sensitivity.csv shows the margin with refunds subtracted.
- **Q7, alternative, not the answer** (total night loss of the city instead of loss per order): Gurugram: −₹265,379.95
- **Q8, alternative, not the answer** (ordered on 2 or more different nights, instead of 2 or more orders): night: 85.33%
- **Q9, alternative, not the answer** (share of orders with a refund, instead of refunded GMV): night: 4.62%, day: 2.99%
- **Q9, alternative, not the answer** (refunds placed by their own time, instead of the time of the order): night: 3.71%, day: 1.66%
- **Q10, alternative, not the answer** (test orders removed before counting duplicates): 3,685 rows
- **Q12:** The lift is computed from the unrounded values, so it can differ slightly from the rounded ones shown.
- **Q12, alternative, not the answer** (only users who ordered at night, instead of all assigned users): free_delivery: 3.4685 orders per user, control: 3.0703 orders per user, lift: 12.97%
<!-- page break -->
## M4. Experiment: free night delivery

**Answer: free delivery raised night orders per customer by 14.85% (95% CI 10.08% to 19.87%), but it needed 66.37% (95% CI 62.22% to 70.51%) to pay for itself, so it lost night margin.** The lift also got smaller: by week 8 no lift can be detected. The primary metric, night orders per assigned customer, was not fixed in advance: its result was already known when this readout was planned.

### Was the test fair?

- **Group sizes:** 21,098 free delivery and 20,902 control. That fits a 50/50 split (p = 0.3389).
- **Orders before launch:** 3.4076 and 3.4141 per customer (standardised difference −0.0021, p = 0.8257).
- **Order value before launch:** ₹575.66 and ₹578.49 (standardised difference −0.0158, p = 0.1335).
- **City mix:** no clear difference (p = 0.4925).
- **Delivery fee on night orders:** ₹0.00 on average for free delivery and ₹25.00 for control. 100.00% and 0.00% of orders had no fee, so each group got what it was assigned.

### Results

| Metric | Free delivery | Control | Difference (95% CI) | Lift (95% CI) | p | Holm p |
|---|---|---|---|---|---|---|
| % of customers with at least 1 night order | 21.53% | 21.18% | 0.35 percentage points (−0.43 to 1.14) | 1.67% (95% CI −2.06% to 5.40%) | 0.3773 | 0.8255 |
| night orders per customer **(primary)** | 0.7467 | 0.6501 | 0.0966 (0.0670 to 0.1262) | 14.85% (95% CI 10.08% to 19.87%) | < 0.0001 | primary |
| night average order value (INR) | ₹475.54 | ₹474.54 | ₹0.99 (−₹4.21 to ₹6.19) | 0.21% (95% CI −0.89% to 1.31%) | 0.7081 | 0.8255 |
| margin per night order (INR) | ₹37.26 | ₹61.99 | −₹24.73 (−₹25.87 to −₹23.59) | −39.89% (95% CI −41.39% to −38.39%) | < 0.0001 | < 0.0001 |
| night margin per customer (INR) | ₹27.82 | ₹40.30 | −₹12.48 (−₹14.16 to −₹10.80) | −30.96% (95% CI −34.36% to −27.56%) | < 0.0001 | < 0.0001 |
| day and night margin per customer (INR) | ₹364.37 | ₹371.84 | −₹7.47 (−₹13.77 to −₹1.16) | −2.01% (95% CI −3.69% to −0.33%) | 0.0204 | 0.0814 |
| day orders per customer | 3.4539 | 3.4213 | 0.0326 (−0.0260 to 0.0912) | 0.95% (95% CI −0.77% to 2.67%) | 0.2752 | 0.8255 |
| weekly change in night orders per customer | −0.0029 | 0.0005 | −0.0034 (−0.0043 to −0.0025) | not used | < 0.0001 | < 0.0001 |

Night order value and margin per night order compare only people who ordered, so they are not a clean comparison of the two random groups. Their errors are clustered by customer, because one customer can place many orders.

### Does it pay?

A night order earns ₹61.99 with the fee and ₹37.26 without it. Free delivery therefore needs 66.37% (95% CI 62.22% to 70.51%) more night orders to earn the same night margin. The measured lift is 14.85% (95% CI 10.08% to 19.87%), far below that.

### Did the effect last?

![Weekly lift in night orders per customer with 95% CI; the dashed line is the lift needed to break even](figures/weekly_lift.svg)

| Period | Night orders, free delivery | Night orders, control | Lift (95% CI) |
|---|---|---|---|
| week 1 | 2,287 | 1,659 | 36.57% (95% CI 26.61% to 46.54%) |
| week 2 | 2,117 | 1,649 | 27.19% (95% CI 17.88% to 36.49%) |
| week 3 | 2,012 | 1,779 | 12.05% (95% CI 3.85% to 20.25%) |
| week 4 | 1,908 | 1,652 | 14.42% (95% CI 5.93% to 22.92%) |
| week 5 | 1,863 | 1,675 | 10.19% (95% CI 1.93% to 18.45%) |
| week 6 | 1,934 | 1,703 | 12.51% (95% CI 4.21% to 20.81%) |
| week 7 | 1,856 | 1,711 | 7.47% (95% CI −0.66% to 15.59%) |
| week 8 | 1,777 | 1,761 | −0.03% (95% CI −7.50% to 7.44%) |
| weeks 1-4 | 8,324 | 6,739 | 22.37% (95% CI 16.50% to 28.25%) |
| weeks 5-8 | 7,430 | 6,850 | 7.46% (95% CI 2.26% to 12.66%) |

- **Main test, per customer:** weekly night orders changed by −0.0029 per week with free delivery and by 0.0005 in control (difference −0.0034, 95% CI −0.0043 to −0.0025, p < 0.0001).
- **Second look, 8 weekly points only:** the lift changed by −4.26 percentage points per week (95% CI −6.29 to −2.23). Eight points are few, so this only supports the main test.
- **Week 8:** the estimate is −0.03%, and its interval allows anything from −7.50% to 7.44%. Slightly fewer orders, no effect and slightly more orders all fit the data.

### By city (exploratory)

The experiment was not planned per city, so these intervals are a guide, not a proof. Profit is per store-night, after the night store cost.

| City | Lift in night orders (95% CI) | Lift needed | Change in night margin per customer (95% CI) | Profit today | Profit if everyone pays (95% CI) |
|---|---|---|---|---|---|
| Bengaluru | 10.74%<br>(2.74% to 18.73%) | 61.14% | −₹12.85<br>(−₹15.73 to −₹9.98) | −₹79.53 | ₹336.74<br>(₹189.44 to ₹484.05) |
| Gurugram | 21.88%<br>(9.52% to 34.24%) | 67.38% | −₹10.43<br>(−₹14.38 to −₹6.47) | −₹1,184.73 | −₹1,011.17<br>(−₹1,115.31 to −₹907.03) |
| Hyderabad | 10.47%<br>(−0.77% to 21.71%) | 69.60% | −₹14.23<br>(−₹18.24 to −₹10.22) | −₹1,178.11 | −₹941.39<br>(−₹1,048.81 to −₹833.97) |
| Mumbai | 18.12%<br>(9.08% to 27.16%) | 69.84% | −₹12.26<br>(−₹15.31 to −₹9.22) | −₹376.88 | −₹27.17<br>(−₹164.73 to ₹110.39) |

### Scenario by city: everyone pays the night fee

**This is a scenario, not a measured result.** It assumes all customers of a city would order like its control customers.

| Period | City | Orders per store-night | Break-even | Profit per store-night, INR (95% CI) |
|---|---|---|---|---|
| weeks 1-8 | Bengaluru | 42.6 | 37.2 | ₹336.74 (₹189.44 to ₹484.05) |
| weeks 1-8 | Gurugram | 21.1 | 37.7 | −₹1,011.17 (−₹1,115.31 to −₹907.03) |
| weeks 1-8 | Hyderabad | 21.5 | 36.3 | −₹941.39 (−₹1,048.81 to −₹833.97) |
| weeks 1-8 | Mumbai | 36.7 | 37.1 | −₹27.17 (−₹164.73 to ₹110.39) |
| weeks 1-8 | All cities | 30.5 | 37.1 | −₹410.75 (−₹473.50 to −₹347.99) |
| weeks 7-8 | Bengaluru | 43.3 | 37.6 | ₹348.02 (₹126.04 to ₹570.01) |
| weeks 7-8 | Gurugram | 21.5 | 36.2 | −₹933.77 (−₹1,098.54 to −₹769.00) |
| weeks 7-8 | Hyderabad | 21.3 | 36.1 | −₹940.42 (−₹1,098.17 to −₹782.67) |
| weeks 7-8 | Mumbai | 38.4 | 36.9 | ₹95.09 (−₹118.16 to ₹308.34) |
| weeks 7-8 | All cities | 31.2 | 36.9 | −₹357.77 (−₹453.55 to −₹261.98) |

Over all 8 weeks, Bengaluru would cover its store cost, Gurugram and Hyderabad would not, and Mumbai is too close to call.

### Several metrics were tested

8 metrics were tested. The primary one is night orders per assigned customer, because question 12 asks for it. Its result was already known when this readout was planned, so it was not fixed in advance. The other 7 have Holm-adjusted p-values. The weekly intervals and the balance checks are not adjusted.

### What is proven

- Free delivery raised night orders per customer over the 8 weeks.
- It lowered night margin per customer, by ₹12.48 (95% CI ₹10.80 to ₹14.16), before store cost.
- The lift was far too small to replace the lost fee.
- The lift got smaller during the 8 weeks.

### What is not proven

- **That more people tried night delivery.** Conversion was 21.53% against 21.18%, which is no clear change.
- **That total margin fell.** Day and night margin per customer was lower by ₹7.47 (95% CI ₹1.16 to ₹13.77), but the p-value is 0.0814 after the Holm correction.
- **That free delivery changes day orders or night order value.**
- **What the lift is after week 8.** The week 8 interval is wide, and there is no later data.
- **The fee scenario.** Nobody who had free delivery was moved back to paying.

### How this result could be wrong

1. **The average hides the change over time.** The 8-week lift mixes a strong start with weaker later weeks, so it probably overstates the lasting effect.
2. **The groups may affect each other.** They share stores and riders, and people in one household can be in both groups. Extra free orders could slow down control orders.
3. **We did not see how customers were assigned.** The checks show no imbalance, but they cannot rule out a difference in something we do not have.
4. **Margin depends on its definition.** Refunds and the night store cost are left out here. The rider cost is one fixed amount per order for each hour, not the real cost of each trip.
5. **The scenario may be too hopeful.** Customers who got used to free delivery may order less than control customers once the fee returns.
6. **Per-order results compare people who chose to order.** Free delivery may attract a different kind of order, so these are not clean causal effects.

## M5. Live dashboard

**Answer: the dashboard is live at [https://zippto-night-owl-ifwktrnom4tlhgswjddbso.streamlit.app/](https://zippto-night-owl-ifwktrnom4tlhgswjddbso.streamlit.app/) and reads the same cleaned data and the same outputs as this report.** Code, queries and decisions are at [https://github.com/theflighttechofficial/zippto-night-owl](https://github.com/theflighttechofficial/zippto-night-owl). The sidebar filters by city, hour band, experiment group and weeks. The top of the page says whether a night order and a day order make or lose money, with the key figures for night and day.

- **Overview:** orders and contribution margin per order by hour band, and margin per order by week for night and day.
- **Unit economics:** the night and day waterfalls, margin per night order by city, and night orders per store-night against break-even.
- **Experiment:** the results table with Holm p-values, the weekly lift against the lift needed, and the fee scenario by city. It always shows the full experiment; the filters do not change it.
- **Drill-down:** every store of a city, then every order of a store with its margin steps, as a CSV download.
- **Answers:** the 12 answers with their definitions and a link to each query.

## M7. AI judgment

**Where AI helped.** AI helped with the coding, SQL queries, charts, tests, structured prompts (setting the cleaning, margin and statistical steps), testing decision options, and drafting the wording of the CFO memo decision.

**How I checked it.** I reviewed the outputs and ran 141 automated tests that recount figures from the raw data, compare SQL answers against outputs/*.csv, check that no number in the report is typed by hand, and inspect the PDF pages.

**One place where it was wrong.** Claude Code typed 28.40% by hand in decision 45 instead of 28.36% (from outputs/decision_support.csv). Earlier Claude chats also miscounted refunds moving between night and day (1,473 vs 2,946 and 1,411 vs 1,357) and suggested calling the −₹7.47 total margin drop proven when its Holm p-value is 0.0814.

**Where I chose not to use it.** I made the initial data cleaning calls (decisions 1 to 3), proposed the minimum-order offer idea, chose the final CFO decision after reviewing the trade-offs, wrote my reflection for M7, and handled package installs, commits and the final submission.

## Bonus 1: do night users order more in the day too?

**Answer: no clear effect.**

- **Cause (random groups):** 3.4539 day orders per customer with free delivery and 3.4213 in control. The lift is 0.95% (95% CI −0.77% to 2.67%), so there is no clear effect.
- **Correlation, not cause:** customers who ordered at night changed their day orders by −0.0066 per week compared with those who did not (95% CI −0.0143 to 0.0010, p = 0.0889). These customers chose to order at night, so this cannot show what night delivery causes.

## Limitations

**Answer: the margin leaves out some real costs, and 8 weeks is short.**

- **Rider cost** is one fixed amount per order for each hour, not the real cost of each trip.
- **Refunds** are left out of the main margin, as question 6 defines it; M2 shows the margin with them.
- **The night store cost** is the only fixed cost in the data. Other costs of running nights are not in it.
- **Only 8 weeks since launch.** The lift was still falling at the end, so the lasting effect is unknown.
- **The city split and the fee scenario are not measured results.** The experiment was planned for all cities together, and nobody who had free delivery was moved back to paying.
- **On-time shares** compare different promises: night orders are promised a longer time than day orders.
<!-- page break -->
## Appendix A: the 12 queries

### Q1: `sql/30_q01.sql`

```sql
-- What: number of delivered orders after cleaning, all 16 weeks.
-- Why: this is the base every other answer is built on.
-- Edge case: refunded orders were delivered, so they count; cancelled orders do not.
SELECT 'all' AS part, count(*) AS value, 'orders' AS unit
FROM orders_delivered;
```

### Q2: `sql/30_q02.sql`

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

### Q3: `sql/30_q03.sql`

```sql
-- What: night orders as a percentage of all delivered orders since launch.
-- Why: shows how big the night business is.
-- Edge case: weeks before launch had no night delivery, so including them would make the share too low.
SELECT 'night' AS part, 100.0 * count(*) FILTER (WHERE is_night) / count(*) AS value, '%' AS unit
FROM orders_delivered
WHERE since_launch;
```

### Q4: `sql/30_q04.sql`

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

### Q5: `sql/30_q05.sql`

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

### Q6: `sql/30_q06.sql`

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

### Q7: `sql/30_q07.sql`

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

### Q8: `sql/30_q08.sql`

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

### Q9: `sql/30_q09.sql`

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

### Q10: `sql/30_q10.sql`

```sql
-- What: raw order rows beyond the first for each order_id.
-- Why: this is how many duplicate rows the cleaning removed.
-- Edge case: counted on all raw rows, so duplicate copies of test orders and refunds are included.
SELECT 'all' AS part, count(*) - count(DISTINCT order_id) AS value, 'rows' AS unit
FROM raw_orders;
```

### Q11: `sql/30_q11.sql`

```sql
-- What: raw order rows stamped in UTC, which are the rows from legacy_pos.
-- Why: these are the rows that needed 5 h 30 min added.
-- Edge case: counted on raw rows, before duplicates and test orders are removed.
SELECT 'all' AS part, count(*) AS value, 'rows' AS unit
FROM raw_orders
WHERE source_system = 'legacy_pos';
```

### Q12: `sql/30_q12.sql`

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

<!-- page break -->
## Appendix B: numbers behind the decision

From `outputs/decision_support.csv` (`pipeline/decision.py`). Items: a goods value that earns the fee, b to d the ₹600 offer, e and f Gurugram and Hyderabad.

| Item | Measure | City | Value |
|---|---|---|---|
| inputs | night fee paid by the control group | All cities | ₹25.00 |
| inputs | offer: minimum order (gmv - discount) | All cities | ₹600.00 |
| a | goods value whose goods margin equals the night fee | All cities | ₹113.64 |
| b | paid night orders | Bengaluru | 4,731 |
| b | paid night orders that already qualify | Bengaluru | 1,024 |
| b | share of paid night orders that already qualify | Bengaluru | 21.64% |
| b | margin before store cost per qualifying order | Bengaluru | ₹135.30 |
| b | lift in qualifying orders needed to break even | Bengaluru | 22.66% |
| c | fee scenario: night orders per store-night | Bengaluru | 42.64 |
| c | store-nights in 8 weeks | Bengaluru | 224 |
| c | worst-case cost of an 8-week test, nobody orders more | Bengaluru | ₹25,844.53 |
| d | customers per group in the test | Bengaluru | 7,187 |
| d | qualifying night orders per customer, 8 weeks, paying the fee | Bengaluru | 0.1438 |
| d | smallest lift the test can detect (80% power, 5% two-sided) | Bengaluru | 14.93% |
| b | paid night orders | Mumbai | 4,067 |
| b | paid night orders that already qualify | Mumbai | 897 |
| b | share of paid night orders that already qualify | Mumbai | 22.06% |
| b | margin before store cost per qualifying order | Mumbai | ₹134.71 |
| b | lift in qualifying orders needed to break even | Mumbai | 22.79% |
| c | fee scenario: night orders per store-night | Mumbai | 36.70 |
| c | store-nights in 8 weeks | Mumbai | 224 |
| c | worst-case cost of an 8-week test, nobody orders more | Mumbai | ₹22,663.45 |
| d | customers per group in the test | Mumbai | 6,320 |
| d | qualifying night orders per customer, 8 weeks, paying the fee | Mumbai | 0.1434 |
| d | smallest lift the test can detect (80% power, 5% two-sided) | Mumbai | 15.78% |
| e | fee scenario: margin per night order at the current fee | Gurugram | ₹61.08 |
| e | fee scenario: night orders per store-night | Gurugram | 21.10 |
| e | night fee that covers the store if no order is lost | Gurugram | ₹72.92 |
| e | share of night orders that can be lost at a fee of 75 | Gurugram | 1.87% |
| e | share of night orders that can be lost at a fee of 99 | Gurugram | 19.31% |
| e | fee scenario: margin per night order at the current fee | Hyderabad | ₹63.28 |
| e | fee scenario: night orders per store-night | Hyderabad | 21.47 |
| e | night fee that covers the store if no order is lost | Hyderabad | ₹68.85 |
| e | share of night orders that can be lost at a fee of 75 | Hyderabad | 5.43% |
| e | share of night orders that can be lost at a fee of 99 | Hyderabad | 21.97% |
| f | night stores now | Gurugram | 4 |
| f | night orders per store-night with 2 stores, fee scenario | Gurugram | 42.20 |
| f | share of fee-paid night orders that can be lost with 2 stores at a fee of 25 | Gurugram | 10.77% |
| f | share of fee-paid night orders that can be lost with 2 stores at a fee of 40 | Gurugram | 28.36% |
| f | night stores now | Hyderabad | 4 |
| f | night orders per store-night with 2 stores, fee scenario | Hyderabad | 42.94 |
| f | share of fee-paid night orders that can be lost with 2 stores at a fee of 25 | Hyderabad | 15.35% |
| f | share of fee-paid night orders that can be lost with 2 stores at a fee of 40 | Hyderabad | 31.57% |
