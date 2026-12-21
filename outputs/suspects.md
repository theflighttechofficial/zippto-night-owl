# Suspected data issues (raw data, nothing fixed yet)

Written by `python -m pipeline.profile`. Every count comes from the query in
`pipeline/profile.py` (list `SUSPECTS`), run on the raw views from `sql/00_load.sql`.
Rows indented with two spaces are sub-checks of the line above.
A count of 0 means the check ran and found nothing.

| Issue | Why it matters | Rows |
|---|---|---:|
| legacy_pos timestamps are UTC (ISO with Z); app timestamps are IST | night/day and since-launch are defined in IST; UTC rows would land 5 h 30 min early | 102,224 |
| legacy_pos rows whose text format is not yyyy-mm-ddThh:mm:ssZ | a second format would need its own parse rule | 0 |
| app rows whose text format is not yyyy-mm-dd hh:mm:ss | a second format would need its own parse rule | 0 |
| Duplicate order rows: extra copies of an order_id (rows beyond the first) | counting them would inflate orders and GMV | 3,702 |
| &nbsp;&nbsp;of which exact copies (every column the same) | safe to drop | 1,133 |
| &nbsp;&nbsp;order_ids whose copies differ in created_at and source_system | one copy is UTC, one is IST; after conversion they should be the same moment | 1,547 |
| &nbsp;&nbsp;of those, copies that are still different moments after converting to IST | if not zero, the copies are not the same order | 0 |
| &nbsp;&nbsp;order_ids whose copies differ in city spelling | dedup must happen on order_id, not on the whole row | 1,794 |
| &nbsp;&nbsp;order_ids whose copies differ in gmv, status, store, rider or customer | if not zero, picking a copy would change the numbers | 0 |
| &nbsp;&nbsp;duplicated refund rows (-R order_ids with more than one copy, extra rows) | a refund counted twice would double the refund amount | 123 |
| Test orders: is_test = True | not real customers; must be removed | 917 |
| &nbsp;&nbsp;test-looking ids (order_id starts with T, or customer_id C_TEST_QA) with is_test = False | a test order the flag missed | 0 |
| &nbsp;&nbsp;test orders with a discount larger than gmv | shows why they must go: net goods revenue would be negative | 171 |
| Order customer_ids not in customers.csv | they cannot be matched to the experiment | 917 |
| &nbsp;&nbsp;of those, not test orders | if not zero, real orders lose their experiment group | 0 |
| City not spelled as one of the 4 canonical names | group-by city would split one city into several | 102,359 |
| &nbsp;&nbsp;city with leading or trailing spaces | 'hyderabad ' and 'Hyderabad' look alike but do not match | 20,665 |
| &nbsp;&nbsp;order city that disagrees with the store's city (after lower-case and trim, aliases aside) | if not zero, the store table is a safer source of city than the order row | 0 |
| Refund rows (order_id ends in -R, status REFUNDED, negative gmv) | they are not orders; they must be attached to the original | 10,128 |
| &nbsp;&nbsp;refund rows whose original order is missing | a refund with nothing to attach to | 0 |
| &nbsp;&nbsp;refund rows that are partial (refund smaller than the original gmv) | refund rate must use refund amounts, not count refunded orders as fully lost | 10,062 |
| &nbsp;&nbsp;refund rows on the other side of night/day from their original order | using the refund's own time would put it in the wrong bucket; use the original's time | 4,357 |
| &nbsp;&nbsp;refund rows dated after the last day of the 16 weeks (IST on or after 2026-11-23) | a store-night calendar built from the data would get a 57th night | 36 |
| Rows with negative gmv that are not refund rows | a negative sale with no refund id | 0 |
| CANCELLED rows | not delivered; out of the answer base | 8,793 |
| Null delivered_minutes on a DELIVERED row | on-time % could not be computed for that order | 0 |
| Numeric columns that do not parse as numbers | would turn into NULL when cast | 0 |
| NIGHT15 promo used outside night hours (IST) | the night promo should only apply 00:00 to 03:59 | 0 |
| Night orders (IST) before launch | night delivery did not exist before 2026-09-28 | 0 |
| Night orders at a store that is not night-enabled | the store-night cost would miss them | 0 |
| Experiment: free_delivery customer charged a delivery fee at night since launch | the treatment did not happen for that order | 0 |
| Experiment: control customer with free delivery at night since launch | control got the treatment (contamination) | 0 |
| Customers in customers.csv with no experiment group | they would drop out of the per-user denominator | 0 |
