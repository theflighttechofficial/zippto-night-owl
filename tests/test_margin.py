"""Checks the margin files on disk. Run python -m pipeline.build first, then python -m pytest.

The costs are read here straight from data/raw/, and five orders are recomputed in plain Python
from the raw files, so a mistake in the SQL cannot hide in the test.
"""

import csv
import json
from datetime import date, datetime, timedelta
from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
MARGIN = f"read_parquet('{(ROOT / 'data/clean/order_margin.parquet').as_posix()}')"
ORDERS = f"read_parquet('{(ROOT / 'data/clean/orders_delivered.parquet').as_posix()}')"

COSTS = json.loads((RAW / "cost_sheet.json").read_text(encoding="utf-8"))
NIGHTLY_COST = COSTS["night_store_cost_per_store_per_night_inr"]
NIGHTS = (date(2026, 11, 22) - date(2026, 9, 28)).days + 1
IST = timedelta(hours=5, minutes=30)

# legacy night with free delivery, night with NIGHT15, 22:00 with SAVE15,
# a refunded order from before launch, a refunded legacy night order
HAND_CHECKED = ["O0165439", "O0165460", "O0147167", "O0000020", "O0169120"]


def read_raw(name):
    with open(RAW / name, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def read_output(name):
    with open(ROOT / "outputs" / name, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def rows(sql):
    return duckdb.connect().execute(sql).fetchall()


def one(sql):
    return rows(sql)[0][0]


def full_store_cost():
    night_stores = [s for s in read_raw("stores.csv") if s["night_enabled"] == "True"]
    return NIGHTS * len(night_stores) * NIGHTLY_COST


def empty_store_night_cost():
    """Cost of the store-nights with no order at all, counted from the orders and not from the build."""
    busy = one(f"SELECT count(DISTINCT (store_id, CAST(ts_ist AS DATE))) FROM {ORDERS} WHERE is_night")
    return full_store_cost() - busy * NIGHTLY_COST


def test_row_count_equals_orders_delivered():
    assert one(f"SELECT count(*) FROM {MARGIN}") == one(f"SELECT count(*) FROM {ORDERS}")
    assert one(f"SELECT count(*) FROM {MARGIN} JOIN {ORDERS} USING (order_id)") == one(f"SELECT count(*) FROM {ORDERS}")


def test_allocated_plus_unallocated_is_the_full_store_cost():
    allocated = one(f"SELECT sum(store_cost_alloc) FROM {MARGIN}")
    assert allocated + empty_store_night_cost() == pytest.approx(full_store_cost(), abs=0.01)


def test_day_orders_carry_no_store_cost():
    assert one(f"SELECT count(*) FROM {MARGIN} WHERE NOT is_night AND store_cost_alloc <> 0") == 0


@pytest.mark.parametrize("column", ["night_per_order", "day_per_order"])
def test_waterfall_steps_add_up(column):
    running, subtotals = 0, 0
    for row in read_output("margin_waterfall.csv"):
        if row["kind"] == "change":
            running += float(row[column])
        else:
            subtotals += 1
            assert float(row[column]) == pytest.approx(running, abs=0.0001), row["step"]
    assert subtotals == 4


def test_waterfall_ends_at_the_order_level_margin():
    last = read_output("margin_waterfall.csv")[-1]
    night, day = rows(f"""SELECT sum(contribution_margin) FILTER (WHERE is_night) / count(*) FILTER (WHERE is_night),
                                 avg(contribution_margin) FILTER (WHERE NOT is_night)
                          FROM {MARGIN} WHERE since_launch""")[0]
    night_orders = one(f"SELECT count(*) FROM {MARGIN} WHERE is_night AND since_launch")
    assert float(last["night_per_order"]) == pytest.approx(night - empty_store_night_cost() / night_orders, abs=0.0001)
    assert float(last["day_per_order"]) == pytest.approx(day, abs=0.0001)


def test_city_totals_equal_the_overall_total():
    table = {r["city"]: float(r["contribution_margin_total"]) for r in read_output("breakeven_by_city.csv")}
    overall = table.pop("All cities")
    assert len(table) == 4
    assert sum(table.values()) == pytest.approx(overall, abs=0.01)
    bands = read_output("margin_by_band_city.csv")
    night = sum(float(r["contribution_margin_total"]) for r in bands if r["hour_band"] == "00-04")
    assert night == pytest.approx(overall, abs=0.01)
    assert sum(int(r["orders"]) for r in bands) == one(f"SELECT count(*) FROM {MARGIN} WHERE since_launch")


def test_empty_hour_band_is_shown():
    bands = read_output("margin_by_band_city.csv")
    assert len(bands) == 6 * 4
    assert [r["orders"] for r in bands if r["hour_band"] == "04-06"] == ["0"] * 4


def test_sensitivity_main_definition_matches_the_waterfall():
    main = {r["bucket"]: r for r in read_output("margin_sensitivity.csv")
            if r["definition_no"] == "1" and r["city"] == "All cities"}
    last = read_output("margin_waterfall.csv")[-1]
    for bucket in ("night", "day"):
        assert float(main[bucket]["contribution_margin_per_order"]) == pytest.approx(float(last[f"{bucket}_per_order"]), abs=0.0001)


def to_ist(row):
    if row["source_system"] == "legacy_pos":
        return datetime.strptime(row["created_at"], "%Y-%m-%dT%H:%M:%SZ") + IST
    return datetime.strptime(row["created_at"], "%Y-%m-%d %H:%M:%S")


@pytest.fixture(scope="module")
def raw_delivered():
    """Delivered, non-test raw rows. Using order_id as the key keeps one copy of each order."""
    return {r["order_id"]: r for r in read_raw("orders.csv") if r["status"] == "DELIVERED" and r["is_test"] == "False"}


@pytest.mark.parametrize("order_id", HAND_CHECKED)
def test_margin_by_hand(order_id, raw_delivered):
    order = raw_delivered[order_id]
    ts = to_ist(order)
    rider = {int(r["hour"]): float(r["rider_cost_per_order"]) for r in read_raw("cost_rider_by_hour.csv")}

    goods_margin = COSTS["gross_margin_on_goods"] * (float(order["gmv"]) - float(order["discount"]))
    before_store = goods_margin + float(order["delivery_fee"]) - rider[ts.hour] - COSTS["packaging_cost_per_order"]
    store_cost = 0
    if ts.hour < 4:
        same_night = [r for r in raw_delivered.values() if r["store_id"] == order["store_id"]
                      and to_ist(r).date() == ts.date() and to_ist(r).hour < 4]
        store_cost = NIGHTLY_COST / len(same_night)

    built = rows(f"""SELECT goods_margin, margin_before_store, store_cost_alloc, contribution_margin
                     FROM {MARGIN} WHERE order_id = '{order_id}'""")[0]
    expected = (goods_margin, before_store, store_cost, before_store - store_cost)
    assert [float(v) for v in built] == pytest.approx(expected, abs=0.0001)
