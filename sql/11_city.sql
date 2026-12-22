-- What: turns the city spellings into 4 names with an explicit mapping table; city_raw keeps the original text.
-- Why: grouping by the raw text would split one city into several.
-- Edge case: a spelling missing from the table gets a NULL city, and the check below stops the build.

-- city_key is the raw spelling after trim and lower-case.
CREATE OR REPLACE TABLE city_map (city_key VARCHAR PRIMARY KEY, city VARCHAR NOT NULL);
INSERT INTO city_map VALUES
    ('bengaluru', 'Bengaluru'),
    ('bangalore', 'Bengaluru'),
    ('blr',       'Bengaluru'),
    ('mumbai',    'Mumbai'),
    ('bombay',    'Mumbai'),
    ('hyderabad', 'Hyderabad'),
    ('hyd',       'Hyderabad'),
    ('gurugram',  'Gurugram'),
    ('gurgaon',   'Gurugram');

CREATE OR REPLACE TABLE orders_city AS
SELECT o.* EXCLUDE (city), o.city AS city_raw, m.city
FROM orders_ts o
LEFT JOIN city_map m ON m.city_key = lower(trim(o.city));

-- Saved as outputs/city_map.csv: one line per raw spelling.
CREATE OR REPLACE TABLE city_map_counts AS
SELECT city_raw, lower(trim(city_raw)) AS city_key, city, count(*) AS raw_rows
FROM orders_city
GROUP BY ALL;

INSERT INTO dq_log
SELECT '11_city',
       'city is not spelled as one of the 4 names',
       'trim, lower-case, then look up in city_map',
       (SELECT count(*) FROM orders_ts),
       (SELECT count(*) FROM orders_city WHERE city_raw IS DISTINCT FROM city),
       (SELECT count(*) FROM orders_city);

INSERT INTO clean_checks
SELECT '11_city', 'every spelling is in city_map', count(*), count(*) FILTER (WHERE city IS NULL)
FROM orders_city;

-- stores.csv is a second source for the city, so it can confirm the mapping.
INSERT INTO clean_checks
SELECT '11_city', 'city matches the city of the store', count(*), count(*) FILTER (WHERE o.city IS DISTINCT FROM s.city)
FROM orders_city o
LEFT JOIN raw_stores s USING (store_id);
