"""Checks the cleaned files on disk. Run python -m pipeline.build first, then python -m pytest.

The tests read the saved parquet and CSV files, not the tables inside the build, so they test what
the dashboard will really use. Raw totals are recounted here from the raw CSV.
"""

from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).resolve().parent.parent
ORDERS = f"read_parquet('{(ROOT / 'data/clean/orders_delivered.parquet').as_posix()}')"
REFUNDS = f"read_parquet('{(ROOT / 'data/clean/refunds.parquet').as_posix()}')"
RAW = f"read_csv('{(ROOT / 'data/raw/orders.csv').as_posix()}', header = true, all_varchar = true)"
STORES = f"read_csv('{(ROOT / 'data/raw/stores.csv').as_posix()}', header = true, all_varchar = true)"
DQ_LOG = f"read_csv('{(ROOT / 'outputs/dq_log.csv').as_posix()}', header = true)"

KEY_COLUMNS = ["order_id", "customer_id", "store_id", "rider_id", "city", "ts_ist", "hour_ist",
               "is_night", "since_launch", "gmv", "discount", "delivery_fee", "on_time", "refund_amt"]


def rows(sql):
    """Runs a query and returns all its rows."""
    return duckdb.connect().execute(sql).fetchall()


def one(sql):
    """Runs a query that returns a single value."""
    return rows(sql)[0][0]


def test_file_is_not_empty():
    # Without this, every "count of bad rows is 0" test would pass on an empty file.
    assert one(f"SELECT count(*) FROM {ORDERS}") > 0


def test_order_id_is_unique():
    assert one(f"SELECT count(*) - count(DISTINCT order_id) FROM {ORDERS}") == 0


def test_no_test_orders():
    assert one(f"""SELECT count(*) FROM {ORDERS}
                   WHERE order_id IN (SELECT order_id FROM {RAW} WHERE is_test = 'True')
                      OR order_id LIKE 'T%' OR customer_id = 'C_TEST_QA'""") == 0


def test_exactly_four_cities():
    cities = rows(f"SELECT DISTINCT city FROM {ORDERS} ORDER BY city")
    assert [c[0] for c in cities] == ["Bengaluru", "Gurugram", "Hyderabad", "Mumbai"]


@pytest.mark.parametrize("column", KEY_COLUMNS)
def test_no_nulls(column):
    assert one(f"SELECT count(*) FROM {ORDERS} WHERE {column} IS NULL") == 0


def test_no_night_order_before_launch():
    assert one(f"SELECT count(*) FROM {ORDERS} WHERE hour(ts_ist) < 4 AND ts_ist < TIMESTAMP '2026-09-28'") == 0


def test_no_night_order_at_a_store_without_night_delivery():
    assert one(f"""SELECT count(*) FROM {ORDERS} o LEFT JOIN {STORES} s USING (store_id)
                   WHERE o.is_night AND s.night_enabled IS DISTINCT FROM 'True'""") == 0


def test_refund_total_is_unchanged():
    # Before: one raw row per refund id. After: refund_amt on the orders, and the refunds file.
    before = one(f"""SELECT -sum(gmv) FROM (
                         SELECT DISTINCT order_id, CAST(gmv AS DECIMAL(10, 2)) AS gmv
                         FROM {RAW} WHERE status = 'REFUNDED')""")
    assert before > 0
    assert one(f"SELECT sum(refund_amt) FROM {ORDERS}") == before
    assert one(f"SELECT sum(refund_amt) FROM {REFUNDS}") == before


def test_dq_log_rows_chain():
    # The log must start at the raw file, end at the clean file, and have no gap in between.
    log = rows(f"SELECT rows_before, rows_after FROM {DQ_LOG}")
    assert log[0][0] == one(f"SELECT count(*) FROM {RAW}")
    assert log[-1][1] == one(f"SELECT count(*) FROM {ORDERS}")
    for (_, after), (next_before, _) in zip(log, log[1:]):
        assert after == next_before
