-- What: one raw view per file in data/raw/, every CSV column read as VARCHAR (text).
-- Why: nothing gets cast silently; later steps cast on purpose, and try_cast shows what fails.
-- Edge case: DuckDB reads an empty CSV field as NULL, so an empty promo_code is NULL here, not ''.
-- Paths are relative, so run this from the repo root.

CREATE OR REPLACE VIEW raw_orders AS
SELECT * FROM read_csv('data/raw/orders.csv', header = true, all_varchar = true);

CREATE OR REPLACE VIEW raw_customers AS
SELECT * FROM read_csv('data/raw/customers.csv', header = true, all_varchar = true);

CREATE OR REPLACE VIEW raw_experiment_assignment AS
SELECT * FROM read_csv('data/raw/experiment_assignment.csv', header = true, all_varchar = true);

CREATE OR REPLACE VIEW raw_stores AS
SELECT * FROM read_csv('data/raw/stores.csv', header = true, all_varchar = true);

CREATE OR REPLACE VIEW raw_riders AS
SELECT * FROM read_csv('data/raw/riders.csv', header = true, all_varchar = true);

CREATE OR REPLACE VIEW raw_cost_rider_by_hour AS
SELECT * FROM read_csv('data/raw/cost_rider_by_hour.csv', header = true, all_varchar = true);

-- cost_sheet.json is a single object with four keys, so it becomes a one-row view.
CREATE OR REPLACE VIEW raw_cost_sheet AS
SELECT * FROM read_json('data/raw/cost_sheet.json');
