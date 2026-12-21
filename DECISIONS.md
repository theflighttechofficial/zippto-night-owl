# Decisions

Every judgment call made during cleaning and analysis, why it was made, and what the alternative was.

| Date | Decision | Reason | Alternative not taken |
|---|---|---|---|
| # | Decision | Reason | Alternative not taken |
|---|----------|--------|------------------------|
| 1 | Keep the first raw row of each duplicate order_id | No duplicate pair differs in gmv, status, store, rider or customer, so the choice changes no number | Keep the IST copy, or the last row |
| 2 | Keep the 36 refund rows dated after 22 Nov | They belong to orders inside the 16 weeks, and refunds are placed by the original order's time | Drop them as out of window |
| 3 | Take city from stores.csv, not the order row | Order city never disagrees with store city, and stores.csv is already canonical (13 spellings in orders) | Clean the 13 spellings with a mapping |
| 4 | Read every CSV column as text in 00_load.sql | Nothing gets cast silently, so bad values show up in the profile | Let DuckDB guess types |