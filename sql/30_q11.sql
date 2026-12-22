-- What: raw order rows stamped in UTC, which are the rows from legacy_pos.
-- Why: these are the rows that needed 5 h 30 min added.
-- Edge case: counted on raw rows, before duplicates and test orders are removed.
SELECT 'all' AS part, count(*) AS value, 'rows' AS unit
FROM raw_orders
WHERE source_system = 'legacy_pos';
