# Decisions

Every judgment call made during cleaning and analysis, why it was made, and what the alternative was.

| # | Decision | Reason | Alternative not taken |
|---|----------|--------|------------------------|
| 1 | Keep one row per order_id: the first when sorted by source_system, created_at, city_raw, so the app copy wins. Removes 3,702 rows (1,133 exact copies, 2,569 that differ) | No duplicate pair differs in gmv, status, store, rider or customer, so the choice changes no number | Keep the first raw row (depends on file order), keep the legacy_pos copy, or SELECT DISTINCT * (leaves 2,569 duplicates in) |
| 2 | Keep the 36 refund rows dated after 22 Nov | They belong to orders inside the 16 weeks, and refunds are placed by the original order's time | Drop them as out of window |
| 3 | Clean the 13 city spellings with an explicit mapping table (102,359 rows changed), keep the original in city_raw, and check the result against stores.csv (0 mismatches) | TODO | Take city straight from stores.csv |
| 4 | Read every CSV column as text in 00_load.sql | Nothing gets cast silently, so bad values show up in the profile | Let DuckDB guess types |
| 5 | Store ts_ist as a plain TIMESTAMP, with 5 h 30 min added to the 102,224 legacy_pos rows | Results do not depend on the machine's timezone (my laptop is IST, Streamlit Cloud is UTC) | TIMESTAMPTZ, which is what DuckDB guesses for created_at |
