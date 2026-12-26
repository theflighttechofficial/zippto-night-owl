# CLAUDE.md — Zippto Night Owl (India AI Open, Round 2, Data Analyst Gen AI)

## What this repo is
Solo analysis for the brief "Zippto Night Owl: are late-night orders making or losing money?"
Due Sat 26 Dec 2026, 11:59 PM IST (the rules page says 26 Dec; the dashboard showed 27 Dec, so plan for 26). Varun must understand
and explain every line in a 15-20 minute AI walkthrough, one attempt, camera on. It asks about code structure, what broke and how
it was fixed, where AI helped and where he chose not to use it, a cleaning decision, how margin was computed, and whether the
experiment result could be wrong.

Fair play (from the rules): solo; fresh repo started after the brief unlocked on 21 Dec; the commit history is read; copied or
shared code means disqualification. Claude Code writes code from Varun's specs; Varun reviews, tests and commits. Never paste code from any other
project or from the separate reference/ folder Claude prepared (that is only for checking numbers).
Work in small steps, explain each file in plain words at its top, and never write code Varun has not asked for.

Deliverables (all must open without a login):
1. Public GitHub repo, created on or after 21 Dec 2026, with commits on every day from 21 to 26 Dec. Queries in the repo must reproduce every number in the report.
2. Live Streamlit dashboard (Streamlit Community Cloud) reading the same cleaned parquet and the same SQL. It must stay up until 31 Jan 2027 (companies open it).
3. Report as `report/report.pdf` in the repo (or a public Google Doc): M1 data quality, M2 unit economics, M3 answer table with queries, M4 experiment readout, M6 one-page CFO memo, M7 AI judgment.

## Data (in data/raw/, from zippto_night_owl_v1.1.zip)
- `orders.csv` 340,249 rows: order_id, customer_id, store_id, rider_id, city, created_at, source_system, status (DELIVERED / REFUNDED / CANCELLED), gmv, discount, delivery_fee, promo_code (SAVE15, NIGHT15, empty), promised_minutes, delivered_minutes, is_test.
- `customers.csv` 42,000 (customer_id, city, signup_date). `experiment_assignment.csv` 42,000 (customer_id, experiment_group free_delivery/control, assigned_at). `stores.csv` 28 (store_id, city, night_enabled). `riders.csv` 240.
- `cost_sheet.json`: gross_margin_on_goods 0.22, packaging_cost_per_order 7.0, night_store_cost_per_store_per_night_inr 2300. Net revenue = 0.22 × (GMV − discount) + delivery_fee.
- `cost_rider_by_hour.csv`: rider cost per order by IST hour.
- `questions.md`: the 12 questions, and the definitions marked [questions.md] below.

## Definitions (source in brackets, use exactly)
- All times in IST [questions.md]. `source_system = 'legacy_pos'` rows are UTC (ISO with `Z`); add 5 h 30 min. `app` rows are already IST [our decision, from the raw data and its README].
- Night = IST hour 0, 1, 2, 3 (00:00:00 to 03:59:59). Everything else is day [questions.md].
- Since launch = IST timestamp >= 2026-09-28 00:00:00 [questions.md].
- Base for answers = cleaned DELIVERED orders (no duplicates, no test orders, canonical city, IST) [questions.md].
- Refund rows: order_id is `<original>-R`, gmv is negative, status REFUNDED. They are not orders [questions.md]. Attach each refund to its original order and use the ORIGINAL order's time for night/day and since-launch [our decision, DECISIONS.md 8].
- Night store cost: every night-enabled store, every night since launch (56 nights × 16 stores), built from the calendar so store-nights with zero orders count [questions.md Q6; the fixed calendar is our decision, DECISIONS.md 12]. Charge it to night orders only: each order carries 2300 / orders in its store-night (column store_cost_alloc) [cost_sheet.json].

## Stack and layout
DuckDB SQL + Python 3.12 (versions pinned in requirements.txt; pandas, scipy, statsmodels, plotly, streamlit, pytest).
```
data/raw/            raw csv (committed if under 50 MB total, else document the download)
data/clean/          parquet, committed: orders_delivered, refunds, order_margin, store_nights
sql/00_load.sql      raw views, all columns VARCHAR first
sql/10_..15_*.sql    one file per cleaning step, in order
sql/16_utc_impact.sql  night/day counts without the UTC fix
sql/20_margin.sql    margin before store cost, per order
sql/21_night_store_cost.sql  store-nights, store cost per order, contribution margin
sql/22_..26_*.sql    margin waterfall, margin by hour band and city, break-even, refund sensitivity, margin by hour band
sql/30_q01..q12.sql  one file per question
sql/31_answer_alternatives.sql  other readings of a question, for footnotes
sql/40_experiment_users.sql  one row per assigned customer, for the experiment
pipeline/profile.py  raw data profile, writes outputs/profile.txt and outputs/suspects.md
pipeline/build.py    runs sql in order, writes data/clean, the csv files in outputs/, report/answer_table.md, report/experiment_readout.md, report/cfo_memo.md, report/report.md and report/report.html
pipeline/answers.py  runs the 12 question files, called by build.py
pipeline/stats.py    experiment readout, called by build.py, writes report/experiment_readout.md
pipeline/decision.py city split of the experiment and numbers behind the CFO decision, called by build.py
pipeline/report.py   writes report/cfo_memo.md, report/report.md, report/report.html, charts in report/figures/ and report/report.pdf
app/streamlit_app.py dashboard page: filters, charts and texts, no SQL
app/queries.py       all SQL of the dashboard, reads data/clean and outputs
.streamlit/config.toml  theme of the dashboard
outputs/             logs, checks, margin tables and answers as csv, all written by the pipeline
report/              answer_table.md, experiment_readout.md, cfo_memo.md, report.md, report.html, report.pdf and figures/
tests/               pytest checks: test_clean.py, test_margin.py, test_answers.py, test_stats.py, test_app.py, test_decision.py, test_report.py
AI_LOG.md            log drafted with Claude Code and checked by Varun: date | task | AI tool | what AI did | how I checked | what broke | how I fixed it (commit) | where I chose not to use AI and why
DECISIONS.md         every judgment call, the reason, and the alternative not taken
```

## Rules
- Every cleaning step appends to `outputs/dq_log.csv`: step, issue, rule, rows_before, rows_affected, rows_after.
- Never change or drop rows silently. No hand-typed numbers in the report: read them from outputs/*.csv.
- One table `orders_delivered` with columns ts_ist, hour_ist, is_night, since_launch, city, refund_amt, on_time. Q1 to Q5, Q8, Q9 and Q12 use it. Q6 and Q7 use `order_margin` and `store_nights`, which are built from it. Q10 and Q11 count raw rows.
- Keep each SQL file short, with a 3-line comment at the top: what, why, edge case.
- Tests must pass before each commit. Small commits with clear messages. Never commit `.env` or keys.
- When unsure about a definition, stop and ask Varun; write the choice in DECISIONS.md.
- Mandatory items count only if they work on the live dashboard link: never break the deployed app; keep bonus features isolated so a failure can't take down other tabs.
- The 3-line submission summary (under 600 characters) and the CFO memo decision are written by Varun himself.
