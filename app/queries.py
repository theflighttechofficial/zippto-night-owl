"""All SQL of the dashboard. streamlit_app.py only draws what these functions return.

- One DuckDB connection is shared by all visitors. The orders stay inside DuckDB, in one table, and
  only small results go to pandas. This keeps the memory low on Streamlit Community Cloud.
- Every query runs on its own cursor, because two visitors cannot use one connection at the same time.
- Small results are remembered, so a click only calculates what changed.
- Filter values are bound parameters ($cities, $bands ...). They are never pasted into the SQL text.
- Paths start from this file, so the app does not depend on the folder it is started from.
"""

from pathlib import Path

import duckdb
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
CLEAN = ROOT / "data" / "clean"
OUTPUTS = ROOT / "outputs"
PAGE_SIZE = 50

# order_margin has every margin step. Only on_time and promised_minutes come from orders_delivered.
# An ENUM stores a repeated text as a small number, which makes the filters about 4 times faster.
LOAD_ORDERS = """
CREATE TYPE city_name AS ENUM (SELECT DISTINCT city FROM order_margin ORDER BY city);
CREATE TYPE band_name AS ENUM (SELECT DISTINCT hour_band FROM order_margin ORDER BY hour_band);
CREATE TYPE group_name AS ENUM (SELECT DISTINCT experiment_group FROM order_margin ORDER BY experiment_group);
CREATE TABLE orders AS
SELECT m.order_id, m.city::city_name AS city, m.store_id, m.customer_id, m.ts_ist, m.week_no,
       m.hour_band::band_name AS hour_band, m.experiment_group::group_name AS experiment_group, m.is_night, m.since_launch,
       m.gmv, m.discount, m.goods_margin, m.delivery_fee, m.net_revenue, m.rider_cost, m.packaging_cost,
       m.margin_before_store, m.store_cost_alloc, m.contribution_margin, d.on_time, d.promised_minutes
FROM order_margin m
JOIN orders_delivered d USING (order_id)
"""

# Every query that follows the 4 filters starts with this and then reads from "picked".
PICKED = """
WITH picked AS (
    SELECT * FROM orders
    WHERE list_contains($cities::VARCHAR[], city::VARCHAR)
      AND list_contains($bands::VARCHAR[], hour_band::VARCHAR)
      AND list_contains($groups::VARCHAR[], experiment_group::VARCHAR)
      AND week_no BETWEEN $first_week AND $last_week
)
"""

# The same measures for the KPI row, the night/day table and the store table.
MEASURES = """
    count(*) AS orders,
    sum(gmv) AS gmv,
    sum(gmv) / count(*) AS aov,
    sum(contribution_margin) AS margin,
    sum(contribution_margin) / count(*) AS margin_per_order,
    100.0 * count(*) FILTER (WHERE on_time) / count(*) AS on_time_pct
"""


@st.cache_resource(show_spinner="Loading the orders ...")
def connect():
    con = duckdb.connect(config={"threads": 2})
    for name in ("order_margin", "orders_delivered"):
        con.read_parquet(str(CLEAN / f"{name}.parquet")).create_view(name)
    con.read_parquet(str(CLEAN / "store_nights.parquet")).create("store_nights")
    con.execute(LOAD_ORDERS)
    before, after = con.execute("SELECT (SELECT count(*) FROM order_margin), (SELECT count(*) FROM orders)").fetchone()
    if before != after:
        raise RuntimeError(f"The join changed the number of orders from {before} to {after}.")
    return con


def query(sql, params=None):
    with connect().cursor() as cursor:
        return cursor.execute(sql, params or {}).df()


@st.cache_data(max_entries=300, show_spinner=False)
def run(sql, params=None):
    """Like query, but remembers small results. Turning a page does not calculate the charts again."""
    return query(sql, params)


@st.cache_data
def output(name):
    """Reads one small result file from outputs/."""
    return pd.read_csv(OUTPUTS / f"{name}.csv")


# ---------- facts about the data, without filters ----------

def weeks():
    """First and last day of every week, and whether night delivery had started."""
    return run("""
        SELECT week_no, min(ts_ist)::DATE AS first_day, max(ts_ist)::DATE AS last_day, bool_or(since_launch) AS since_launch
        FROM orders GROUP BY week_no ORDER BY week_no""").set_index("week_no")


def facts():
    """Fixed inputs that the texts mention: the two delivery promises and the costs."""
    return run("""
        SELECT max(promised_minutes) FILTER (WHERE is_night) AS night_promise,
               max(promised_minutes) FILTER (WHERE NOT is_night) AS day_promise,
               100.0 * sum(goods_margin) / sum(gmv - discount) AS goods_margin_pct,
               max(packaging_cost) AS packaging_cost,
               (SELECT max(store_night_cost) FROM store_nights) AS store_night_cost
        FROM orders""").iloc[0]


# ---------- queries that follow all 4 filters ----------

def totals(filters):
    return run(PICKED + f"SELECT {MEASURES} FROM picked", filters).iloc[0]


def night_vs_day(filters):
    """One row for night and one for day. Repeat rate = customers with 2+ orders / customers with 1+."""
    return run(PICKED + f""",
        customers AS (SELECT is_night, customer_id, count(*) AS n FROM picked GROUP BY ALL),
        repeats AS (
            SELECT is_night, 100.0 * count(*) FILTER (WHERE n >= 2) / count(*) AS repeat_pct
            FROM customers GROUP BY is_night
        )
        SELECT is_night, {MEASURES}, any_value(repeat_pct) AS repeat_pct
        FROM picked JOIN repeats USING (is_night)
        GROUP BY is_night""", filters).set_index("is_night")


def by_hour_band(filters):
    """Starts from the picked hour bands, so a band without orders shows 0 instead of going missing."""
    return run(PICKED + """
        SELECT b.hour_band, b.hour_band = '00-04' AS is_night, count(p.order_id) AS orders,
               sum(p.contribution_margin) / nullif(count(p.order_id), 0) AS margin_per_order
        FROM (SELECT unnest($bands::VARCHAR[]) AS hour_band) b
        LEFT JOIN picked p USING (hour_band)
        GROUP BY b.hour_band ORDER BY b.hour_band""", filters)


def by_week(filters):
    return run(PICKED + """
        SELECT week_no, is_night, count(*) AS orders, sum(contribution_margin) / count(*) AS margin_per_order
        FROM picked GROUP BY week_no, is_night ORDER BY week_no, is_night""", filters)


def margin_steps(filters):
    """Average rupees per order at each margin step, for night and day."""
    return run(PICKED + """
        SELECT is_night, avg(goods_margin) AS goods_margin, avg(delivery_fee) AS delivery_fee, avg(rider_cost) AS rider_cost,
               avg(packaging_cost) AS packaging_cost, avg(store_cost_alloc) AS store_cost,
               avg(contribution_margin) AS contribution_margin
        FROM picked GROUP BY is_night""", filters).set_index("is_night")


def night_margin_by_city(filters):
    return run(PICKED + """
        SELECT city, count(*) AS night_orders, sum(contribution_margin) / count(*) AS margin_per_order
        FROM picked WHERE is_night GROUP BY city ORDER BY city""", filters)


def stores(filters, city):
    return run(PICKED + f"""
        SELECT store_id, {MEASURES}, count(*) FILTER (WHERE is_night) AS night_orders
        FROM picked WHERE city = $city GROUP BY store_id ORDER BY store_id""", {**filters, "city": city})


ORDER_COLUMNS = """order_id, ts_ist, CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS kind, experiment_group, gmv, discount,
               goods_margin, delivery_fee, net_revenue, rider_cost, packaging_cost, margin_before_store,
               store_cost_alloc, contribution_margin, on_time"""


def orders_page(filters, store, page):
    """One page of a store's orders, oldest first."""
    return run(PICKED + f"""
        SELECT {ORDER_COLUMNS} FROM picked WHERE store_id = $store
        ORDER BY ts_ist, order_id LIMIT {PAGE_SIZE} OFFSET $skip""",
               {**filters, "store": store, "skip": (page - 1) * PAGE_SIZE})


def orders_csv(filters, store):
    """All matching orders of one store as a CSV file. Runs only when somebody clicks Download, and is not remembered."""
    orders = query(PICKED + f"SELECT {ORDER_COLUMNS} FROM picked WHERE store_id = $store ORDER BY ts_ist, order_id",
                   {**filters, "store": store})
    return orders.to_csv(index=False).encode("utf-8")


# ---------- break-even: city and week filters only ----------

def breakeven(filters):
    """Orders per store-night a city needs to pay for its night stores, and what it gets.

    Hour band and experiment group are left out on purpose: all orders of a store share its nightly cost.
    Weeks before launch have no store-nights, so they drop out by themselves.
    """
    return run("""
        WITH nights AS (
            SELECT city, count(*) AS store_nights, sum(store_night_cost) AS store_cost, sum(night_orders) AS night_orders
            FROM store_nights
            WHERE list_contains($cities::VARCHAR[], city)
              AND night BETWEEN (SELECT min(ts_ist)::DATE FROM orders WHERE week_no = $first_week)
                            AND (SELECT max(ts_ist)::DATE FROM orders WHERE week_no = $last_week)
            GROUP BY city
        ),
        margins AS (
            SELECT city, sum(margin_before_store) / count(*) AS margin_before_store
            FROM orders WHERE is_night AND week_no BETWEEN $first_week AND $last_week GROUP BY city
        )
        SELECT city, night_orders / store_nights AS actual, margin_before_store,
               CASE WHEN margin_before_store > 0 THEN store_cost / store_nights / margin_before_store END AS breakeven
        FROM nights JOIN margins USING (city) ORDER BY city""",
               {key: filters[key] for key in ("cities", "first_week", "last_week")})
