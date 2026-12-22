# Experiment readout: free night delivery

Written by `python -m pipeline.build` from the CSV files in `outputs/`. Do not edit by hand.

**Free delivery raised night orders per customer by 14.85% (95% CI 10.08% to 19.87%). It needed 66.37% to pay for itself, so it lost night margin. The lift also got smaller over the 8 weeks.**

How it was measured: every assigned customer counts, with zero if they never ordered (intention to treat). The period is the 8 weeks since launch. Margins are in INR, before the night store cost, and leave refunds out.

## Was the test fair?

- **Group sizes:** 21,098 free delivery and 20,902 control. That fits a 50/50 split (p = 0.3389).
- **Orders before launch:** 3.4076 and 3.4141 per customer (standardised difference −0.0021, p = 0.8257).
- **Order value before launch:** ₹575.66 and ₹578.49 (standardised difference −0.0158, p = 0.1335).
- **City mix:** no clear difference (p = 0.4925).
- **Delivery fee on night orders:** ₹0.00 on average for free delivery and ₹25.00 for control. 100.00% and 0.00% of orders had no fee, so each group got what it was assigned.

## Results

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

## Does it pay?

A night order earns ₹61.99 with the fee and ₹37.26 without it. Free delivery therefore needs 66.37% (95% CI 62.22% to 70.51%) more night orders to earn the same night margin. The measured lift is 14.85% (95% CI 10.08% to 19.87%), far below that.

## Did the effect last?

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

## Bonus 1: do night users order more in the day too?

- **Cause (random groups):** 3.4539 day orders per customer with free delivery and 3.4213 in control. The lift is 0.95% (95% CI −0.77% to 2.67%), so there is no clear effect.
- **Correlation, not cause:** customers who ordered at night changed their day orders by −0.0066 per week compared with those who did not (95% CI −0.0143 to 0.0010, p = 0.0889). These customers chose to order at night, so this cannot show what night delivery causes.

## Scenario by city: everyone pays the night fee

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

## Several metrics were tested

8 metrics were tested. The primary one is night orders per assigned customer, because question 12 asks for it. Its result was already known when this readout was planned, so it was not fixed in advance. The other 7 have Holm-adjusted p-values. The weekly intervals and the balance checks are not adjusted.

## What is proven

- Free delivery raised night orders per customer over the 8 weeks.
- It lowered night margin per customer, by ₹12.48 (95% CI ₹10.80 to ₹14.16), before store cost.
- The lift was far too small to replace the lost fee.
- The lift got smaller during the 8 weeks.

## What is not proven

- **That more people tried night delivery.** Conversion was 21.53% against 21.18%, which is no clear change.
- **That total margin fell.** Day and night margin per customer was lower by ₹7.47 (95% CI ₹1.16 to ₹13.77), but the p-value is 0.0814 after the Holm correction.
- **That free delivery changes day orders or night order value.**
- **What the lift is after week 8.** The week 8 interval is wide, and there is no later data.
- **The fee scenario.** Nobody who had free delivery was moved back to paying.

## How this result could be wrong

1. **The average hides the change over time.** The 8-week lift mixes a strong start with weaker later weeks, so it probably overstates the lasting effect.
2. **The groups may affect each other.** They share stores and riders, and people in one household can be in both groups. Extra free orders could slow down control orders.
3. **We did not see how customers were assigned.** The checks show no imbalance, but they cannot rule out a difference in something we do not have.
4. **Margin depends on its definition.** Refunds and the night store cost are left out here. The rider cost is one fixed amount per order for each hour, not the real cost of each trip.
5. **The scenario may be too hopeful.** Customers who got used to free delivery may order less than control customers once the fee returns.
6. **Per-order results compare people who chose to order.** Free delivery may attract a different kind of order, so these are not clean causal effects.
