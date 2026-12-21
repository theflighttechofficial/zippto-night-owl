"""Profiles the raw data before any cleaning. It changes nothing.

It loads the raw views from sql/00_load.sql (every column read as text) and writes two files:
- outputs/profile.txt: per table, row count, distinct ids, nulls per column and the values of
  low-cardinality columns; then created_at formats per source_system, duplicate order_ids,
  refund rows (-R), negative gmv and test orders.
- outputs/suspects.md: every suspected data issue with the row count from a query, so no number
  is typed by hand. The cleaning steps in sql/10_* to 15_* decide what to do about each one.

Run from the repo root: python -m pipeline.profile
"""

from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs"

TABLES = [
    "raw_orders",
    "raw_customers",
    "raw_experiment_assignment",
    "raw_stores",
    "raw_riders",
    "raw_cost_rider_by_hour",
]

# A column with this many distinct values or fewer gets its values listed with counts.
LOW_CARDINALITY = 30

# The four city names used in stores.csv and customers.csv. Anything else in orders is a variant.
CANONICAL_CITIES = "('Bengaluru', 'Mumbai', 'Hyderabad', 'Gurugram')"

# created_at as an IST timestamp, used only for checks here (the real conversion is sql/10).
# legacy_pos rows are UTC with a Z, so they get +5 h 30 min; app rows are already IST.
TS_IST = """CASE WHEN source_system = 'legacy_pos'
                 THEN strptime(created_at, '%Y-%m-%dT%H:%M:%SZ') + INTERVAL 330 MINUTE
                 ELSE strptime(created_at, '%Y-%m-%d %H:%M:%S') END"""


def connect():
    con = duckdb.connect()
    con.execute((ROOT / "sql" / "00_load.sql").read_text())
    # A helper table for the checks: raw orders plus the row's position in the file
    # (so two copies of one order_id can be told apart) and an IST timestamp.
    con.execute(f"""
        CREATE TEMP TABLE o AS
        SELECT row_number() OVER () AS file_row, *, {TS_IST} AS ts_ist
        FROM raw_orders
    """)
    return con


def scalar(con, sql):
    return con.execute(sql).fetchone()[0]


def table_text(con, sql):
    """Runs a query and returns the result as a plain text table."""
    df = con.execute(sql).df()
    return df.to_string(index=False) if len(df) else "(no rows)"


def profile_tables(con, lines):
    for t in TABLES:
        cols = [r[0] for r in con.execute(f"DESCRIBE {t}").fetchall()]
        lines.append(f"\n=== {t} ===")
        lines.append(f"rows: {scalar(con, f'SELECT count(*) FROM {t}'):,}")

        for c in cols:
            if c.endswith("_id"):
                n = scalar(con, f"SELECT count(DISTINCT {c}) FROM {t}")
                lines.append(f"distinct {c}: {n:,}")

        lines.append("nulls per column:")
        for c in cols:
            n = scalar(con, f"SELECT count(*) - count({c}) FROM {t}")
            lines.append(f"  {c}: {n:,}")

        for c in cols:
            if scalar(con, f"SELECT count(DISTINCT {c}) FROM {t}") <= LOW_CARDINALITY:
                lines.append(f"values of {c}:")
                # Quotes around the value make trailing spaces visible.
                lines.append(table_text(con, f"""
                    SELECT '"' || coalesce({c}, '<NULL>') || '"' AS value, count(*) AS rows
                    FROM {t} GROUP BY {c}
                    ORDER BY try_cast({c} AS DOUBLE) NULLS LAST, {c}"""))


def profile_orders(con, lines):
    lines.append("\n=== raw_orders: created_at formats per source_system ===")
    lines.append("(each digit shown as d; min and max are compared as text, which works within one format)")
    lines.append(table_text(con, """
        SELECT source_system,
               regexp_replace(created_at, '[0-9]', 'd', 'g') AS format,
               count(*) AS rows, min(created_at) AS min, max(created_at) AS max
        FROM o GROUP BY ALL ORDER BY ALL"""))

    lines.append("\n=== raw_orders: order_ids that appear more than once ===")
    lines.append(table_text(con, """
        SELECT copies, count(*) AS order_ids, CAST(sum(copies) AS BIGINT) AS rows
        FROM (SELECT order_id, count(*) AS copies FROM o GROUP BY 1 HAVING count(*) > 1)
        GROUP BY 1"""))
    lines.append("duplicated order_ids by status:")
    lines.append(table_text(con, """
        SELECT status, count(DISTINCT order_id) AS order_ids
        FROM o WHERE order_id IN (SELECT order_id FROM o GROUP BY 1 HAVING count(*) > 1)
        GROUP BY 1 ORDER BY 1"""))
    lines.append("how the copies differ (order_ids where the column is not the same in every copy):")
    cols = [r[0] for r in con.execute("DESCRIBE raw_orders").fetchall()]
    for c in cols:
        n = scalar(con, f"""
            SELECT count(*) FROM (
                SELECT order_id FROM o GROUP BY 1
                HAVING count(*) > 1 AND count(DISTINCT coalesce({c}, '<NULL>')) > 1)""")
        lines.append(f"  {c}: {n:,}")
    n = scalar(con, """
        SELECT count(*) FROM (
            SELECT order_id FROM o GROUP BY 1
            HAVING count(*) > 1 AND count(DISTINCT ts_ist) > 1)""")
    lines.append(f"  created_at after converting to IST: {n:,}")
    lines.append("examples where created_at differs:")
    lines.append(table_text(con, """
        SELECT a.order_id, a.created_at, a.source_system, b.created_at AS created_at_2,
               b.source_system AS source_system_2, a.city, b.city AS city_2
        FROM o a JOIN o b ON a.order_id = b.order_id AND a.file_row < b.file_row
        WHERE a.created_at <> b.created_at ORDER BY a.order_id LIMIT 5"""))

    lines.append("\n=== raw_orders: order_ids ending in -R (refund rows) ===")
    lines.append(table_text(con, """
        SELECT status, count(*) AS rows, count(DISTINCT order_id) AS order_ids,
               CAST(count_if(try_cast(gmv AS DOUBLE) < 0) AS BIGINT) AS negative_gmv_rows,
               CAST(count_if(replace(order_id, '-R', '') IN (SELECT order_id FROM o)) AS BIGINT) AS original_found
        FROM o WHERE order_id LIKE '%-R' GROUP BY 1"""))
    lines.append("examples (refund row next to its original order):")
    lines.append(table_text(con, """
        SELECT r.order_id, r.created_at, r.source_system, r.gmv,
               g.created_at AS original_created_at, g.gmv AS original_gmv, g.status AS original_status
        FROM o r JOIN (SELECT DISTINCT order_id, created_at, gmv, status FROM o) g
          ON g.order_id = replace(r.order_id, '-R', '')
        WHERE r.order_id LIKE '%-R' ORDER BY r.order_id LIMIT 5"""))

    lines.append("\n=== raw_orders: rows with negative gmv ===")
    lines.append(table_text(con, """
        SELECT status, order_id LIKE '%-R' AS id_ends_in_R, count(*) AS rows
        FROM o WHERE try_cast(gmv AS DOUBLE) < 0 GROUP BY ALL ORDER BY ALL"""))

    lines.append("\n=== raw_orders: test orders ===")
    lines.append("is_test flag against ids that look like tests (order_id not O + digits, or customer_id has TEST):")
    lines.append(table_text(con, """
        SELECT is_test,
               NOT regexp_full_match(order_id, 'O[0-9]{7}(-R)?') AS odd_order_id,
               customer_id LIKE '%TEST%' AS test_customer_id,
               count(*) AS rows
        FROM o GROUP BY ALL ORDER BY ALL"""))
    lines.append("examples:")
    lines.append(table_text(con, """
        SELECT order_id, customer_id, store_id, city, status, gmv, discount, promo_code, is_test
        FROM o WHERE is_test = 'True' ORDER BY order_id LIMIT 5"""))


# Each suspect: (issue, why it matters, query that returns the row count).
# Order follows the cleaning steps in sql/10_* to 15_*.
SUSPECTS = [
    ("legacy_pos timestamps are UTC (ISO with Z); app timestamps are IST",
     "night/day and since-launch are defined in IST; UTC rows would land 5 h 30 min early",
     "SELECT count(*) FROM o WHERE source_system = 'legacy_pos'"),
    ("legacy_pos rows whose text format is not yyyy-mm-ddThh:mm:ssZ",
     "a second format would need its own parse rule",
     """SELECT count(*) FROM o WHERE source_system = 'legacy_pos'
        AND NOT regexp_full_match(created_at, '\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2}Z')"""),
    ("app rows whose text format is not yyyy-mm-dd hh:mm:ss",
     "a second format would need its own parse rule",
     """SELECT count(*) FROM o WHERE source_system = 'app'
        AND NOT regexp_full_match(created_at, '\\d{4}-\\d{2}-\\d{2} \\d{2}:\\d{2}:\\d{2}')"""),
    ("Duplicate order rows: extra copies of an order_id (rows beyond the first)",
     "counting them would inflate orders and GMV",
     "SELECT count(*) - count(DISTINCT order_id) FROM o"),
    ("  of which exact copies (every column the same)",
     "safe to drop",
     "SELECT count(*) - (SELECT count(*) FROM (SELECT DISTINCT * FROM raw_orders)) FROM o"),
    ("  order_ids whose copies differ in created_at and source_system",
     "one copy is UTC, one is IST; after conversion they should be the same moment",
     """SELECT count(*) FROM (SELECT order_id FROM o GROUP BY 1
        HAVING count(*) > 1 AND count(DISTINCT created_at) > 1)"""),
    ("  of those, copies that are still different moments after converting to IST",
     "if not zero, the copies are not the same order",
     """SELECT count(*) FROM (SELECT order_id FROM o GROUP BY 1
        HAVING count(*) > 1 AND count(DISTINCT ts_ist) > 1)"""),
    ("  order_ids whose copies differ in city spelling",
     "dedup must happen on order_id, not on the whole row",
     """SELECT count(*) FROM (SELECT order_id FROM o GROUP BY 1
        HAVING count(*) > 1 AND count(DISTINCT city) > 1)"""),
    ("  order_ids whose copies differ in gmv, status, store, rider or customer",
     "if not zero, picking a copy would change the numbers",
     """SELECT count(*) FROM (SELECT order_id FROM o GROUP BY 1 HAVING count(*) > 1 AND (
        count(DISTINCT gmv) > 1 OR count(DISTINCT status) > 1 OR count(DISTINCT store_id) > 1
        OR count(DISTINCT rider_id) > 1 OR count(DISTINCT customer_id) > 1))"""),
    ("  duplicated refund rows (-R order_ids with more than one copy, extra rows)",
     "a refund counted twice would double the refund amount",
     "SELECT count(*) - count(DISTINCT order_id) FROM o WHERE order_id LIKE '%-R'"),
    ("Test orders: is_test = True",
     "not real customers; must be removed",
     "SELECT count(*) FROM o WHERE is_test = 'True'"),
    ("  test-looking ids (order_id starts with T, or customer_id C_TEST_QA) with is_test = False",
     "a test order the flag missed",
     """SELECT count(*) FROM o WHERE is_test = 'False'
        AND (order_id LIKE 'T%' OR customer_id LIKE '%TEST%')"""),
    ("  test orders with a discount larger than gmv",
     "shows why they must go: net goods revenue would be negative",
     """SELECT count(*) FROM o WHERE is_test = 'True'
        AND try_cast(discount AS DOUBLE) > try_cast(gmv AS DOUBLE)"""),
    ("Order customer_ids not in customers.csv",
     "they cannot be matched to the experiment",
     "SELECT count(*) FROM o WHERE customer_id NOT IN (SELECT customer_id FROM raw_customers)"),
    ("  of those, not test orders",
     "if not zero, real orders lose their experiment group",
     """SELECT count(*) FROM o WHERE is_test = 'False'
        AND customer_id NOT IN (SELECT customer_id FROM raw_customers)"""),
    ("City not spelled as one of the 4 canonical names",
     "group-by city would split one city into several",
     f"SELECT count(*) FROM o WHERE city NOT IN {CANONICAL_CITIES}"),
    ("  city with leading or trailing spaces",
     "'hyderabad ' and 'Hyderabad' look alike but do not match",
     "SELECT count(*) FROM o WHERE city <> trim(city)"),
    ("  order city that disagrees with the store's city (after lower-case and trim, aliases aside)",
     "if not zero, the store table is a safer source of city than the order row",
     f"""SELECT count(*) FROM o JOIN raw_stores s USING (store_id)
         WHERE lower(trim(o.city)) <> lower(s.city)
         AND o.city NOT IN ('BLR', 'Bangalore', 'Bombay', 'Gurgaon', 'Hyd')"""),
    ("Refund rows (order_id ends in -R, status REFUNDED, negative gmv)",
     "they are not orders; they must be attached to the original",
     "SELECT count(*) FROM o WHERE order_id LIKE '%-R'"),
    ("  refund rows whose original order is missing",
     "a refund with nothing to attach to",
     """SELECT count(*) FROM o WHERE order_id LIKE '%-R'
        AND replace(order_id, '-R', '') NOT IN (SELECT order_id FROM o)"""),
    ("  refund rows that are partial (refund smaller than the original gmv)",
     "refund rate must use refund amounts, not count refunded orders as fully lost",
     """SELECT count(*) FROM o r JOIN (SELECT DISTINCT order_id, gmv FROM o) g
        ON g.order_id = replace(r.order_id, '-R', '')
        WHERE r.order_id LIKE '%-R' AND -try_cast(r.gmv AS DOUBLE) < try_cast(g.gmv AS DOUBLE)"""),
    ("  refund rows on the other side of night/day from their original order",
     "using the refund's own time would put it in the wrong bucket; use the original's time",
     """SELECT count(*) FROM o r JOIN (SELECT DISTINCT order_id, ts_ist FROM o) g
        ON g.order_id = replace(r.order_id, '-R', '')
        WHERE r.order_id LIKE '%-R' AND (hour(r.ts_ist) < 4) <> (hour(g.ts_ist) < 4)"""),
    ("  refund rows dated after the last day of the 16 weeks (IST on or after 2026-11-23)",
     "a store-night calendar built from the data would get a 57th night",
     "SELECT count(*) FROM o WHERE order_id LIKE '%-R' AND ts_ist >= TIMESTAMP '2026-11-23'"),
    ("Rows with negative gmv that are not refund rows",
     "a negative sale with no refund id",
     "SELECT count(*) FROM o WHERE try_cast(gmv AS DOUBLE) < 0 AND order_id NOT LIKE '%-R'"),
    ("CANCELLED rows",
     "not delivered; out of the answer base",
     "SELECT count(*) FROM o WHERE status = 'CANCELLED'"),
    ("Null delivered_minutes on a DELIVERED row",
     "on-time % could not be computed for that order",
     "SELECT count(*) FROM o WHERE status = 'DELIVERED' AND delivered_minutes IS NULL"),
    ("Numeric columns that do not parse as numbers",
     "would turn into NULL when cast",
     """SELECT count(*) FROM o WHERE try_cast(gmv AS DOUBLE) IS NULL
        OR try_cast(discount AS DOUBLE) IS NULL OR try_cast(delivery_fee AS DOUBLE) IS NULL
        OR try_cast(promised_minutes AS INTEGER) IS NULL
        OR (delivered_minutes IS NOT NULL AND try_cast(delivered_minutes AS DOUBLE) IS NULL)"""),
    ("NIGHT15 promo used outside night hours (IST)",
     "the night promo should only apply 00:00 to 03:59",
     "SELECT count(*) FROM o WHERE promo_code = 'NIGHT15' AND hour(ts_ist) >= 4"),
    ("Night orders (IST) before launch",
     "night delivery did not exist before 2026-09-28",
     """SELECT count(*) FROM o WHERE order_id NOT LIKE '%-R' AND hour(ts_ist) < 4
        AND ts_ist < TIMESTAMP '2026-09-28'"""),
    ("Night orders at a store that is not night-enabled",
     "the store-night cost would miss them",
     """SELECT count(*) FROM o JOIN raw_stores s USING (store_id)
        WHERE o.order_id NOT LIKE '%-R' AND hour(o.ts_ist) < 4 AND s.night_enabled <> 'True'"""),
    ("Experiment: free_delivery customer charged a delivery fee at night since launch",
     "the treatment did not happen for that order",
     """SELECT count(*) FROM o JOIN raw_experiment_assignment e USING (customer_id)
        WHERE o.order_id NOT LIKE '%-R' AND hour(o.ts_ist) < 4 AND o.ts_ist >= TIMESTAMP '2026-09-28'
        AND e.experiment_group = 'free_delivery' AND try_cast(o.delivery_fee AS DOUBLE) <> 0"""),
    ("Experiment: control customer with free delivery at night since launch",
     "control got the treatment (contamination)",
     """SELECT count(*) FROM o JOIN raw_experiment_assignment e USING (customer_id)
        WHERE o.order_id NOT LIKE '%-R' AND hour(o.ts_ist) < 4 AND o.ts_ist >= TIMESTAMP '2026-09-28'
        AND e.experiment_group = 'control' AND try_cast(o.delivery_fee AS DOUBLE) = 0"""),
    ("Customers in customers.csv with no experiment group",
     "they would drop out of the per-user denominator",
     """SELECT count(*) FROM raw_customers
        WHERE customer_id NOT IN (SELECT customer_id FROM raw_experiment_assignment)"""),
]


def write_suspects(con):
    rows = [(issue, why, scalar(con, sql)) for issue, why, sql in SUSPECTS]
    md = [
        "# Suspected data issues (raw data, nothing fixed yet)",
        "",
        "Written by `python -m pipeline.profile`. Every count comes from the query in",
        "`pipeline/profile.py` (list `SUSPECTS`), run on the raw views from `sql/00_load.sql`.",
        "Rows indented with two spaces are sub-checks of the line above.",
        "A count of 0 means the check ran and found nothing.",
        "",
        "| Issue | Why it matters | Rows |",
        "|---|---|---:|",
    ]
    for issue, why, n in rows:
        md.append(f"| {issue.replace('  ', '&nbsp;&nbsp;', 1) if issue.startswith('  ') else issue} | {why} | {n:,} |")
    (OUT / "suspects.md").write_text("\n".join(md) + "\n", encoding="utf-8")


def main():
    OUT.mkdir(exist_ok=True)
    con = connect()
    lines = ["Raw data profile (from sql/00_load.sql, every column read as text). Nothing is fixed here."]
    profile_tables(con, lines)
    profile_orders(con, lines)
    (OUT / "profile.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    write_suspects(con)
    print(f"wrote {OUT / 'profile.txt'} and {OUT / 'suspects.md'}")


if __name__ == "__main__":
    main()
