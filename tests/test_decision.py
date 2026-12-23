"""Checks the numbers behind the CFO decision. Run python -m pipeline.build first, then python -m pytest.

Every number in outputs/decision_support.csv and outputs/experiment_by_city.csv is worked out a second time
here, with plain SQL and numpy on the saved files, the raw cost sheet and the other output tables.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy.stats import norm

from pipeline.decision import (FEE_CITIES, OFFER_CITIES, OFFER_MIN_ORDER, RAISED_FEE, STORES_AFTER_CUT, TEST_SHARE,
                               TRIAL_FEES)

ROOT = Path(__file__).resolve().parent.parent
COSTS = json.loads((ROOT / "data" / "raw" / "cost_sheet.json").read_text(encoding="utf-8"))
STORE_COST = COSTS["night_store_cost_per_store_per_night_inr"]


def output(name):
    return pd.read_csv(ROOT / "outputs" / f"{name}.csv")


SUPPORT = output("decision_support")
BY_CITY = output("experiment_by_city").set_index("city")
SCENARIO = output("fee_scenario_by_city").query("period == 'weeks 1-8'").set_index("city")


def support(item, measure, city):
    rows = SUPPORT[(SUPPORT["item"] == item) & (SUPPORT["measure"] == measure) & (SUPPORT["city"] == city)]
    assert len(rows) == 1, (item, measure, city)
    return rows["value"].iloc[0]


def test_the_night_fee_is_the_fee_control_paid(con):
    fees = con.execute("SELECT DISTINCT delivery_fee FROM order_margin WHERE is_night AND experiment_group = 'control'").fetchall()
    assert len(fees) == 1
    assert support("inputs", "night fee paid by the control group", "All cities") == float(fees[0][0])


def test_a_goods_value_that_earns_the_fee():
    fee = support("inputs", "night fee paid by the control group", "All cities")
    value = support("a", "goods value whose goods margin equals the night fee", "All cities")
    assert value * COSTS["gross_margin_on_goods"] == pytest.approx(fee)


@pytest.mark.parametrize("city", OFFER_CITIES)
def test_b_c_d_the_offer_above_the_minimum_order(con, city):
    fee = support("inputs", "night fee paid by the control group", "All cities")
    paid, qualifying, margin = con.execute(f"""
        SELECT count(*), count(*) FILTER (WHERE gmv - discount >= {OFFER_MIN_ORDER}),
               avg(margin_before_store - {fee}) FILTER (WHERE gmv - discount >= {OFFER_MIN_ORDER})
        FROM order_margin WHERE is_night AND since_launch AND delivery_fee > 0 AND city = ?""", [city]).fetchone()
    share = qualifying / paid
    assert support("b", "paid night orders", city) == paid
    assert support("b", "share of paid night orders that already qualify", city) == pytest.approx(100 * share)
    assert support("b", "lift in qualifying orders needed to break even", city) == pytest.approx(100 * fee / float(margin))

    nights = con.execute("SELECT count(*) FROM store_nights WHERE city = ?", [city]).fetchone()[0]
    cost = TEST_SHARE * share * SCENARIO.loc[city, "orders_per_store_night"] * fee * nights
    assert support("c", "worst-case cost of an 8-week test, nobody orders more", city) == pytest.approx(cost, rel=1e-8)

    # Qualifying orders per control customer, with zeros for customers who had none.
    counts = np.array([n for (n,) in con.execute(f"""
        SELECT count(o.order_id) FROM raw_experiment_assignment e JOIN raw_customers c USING (customer_id)
        LEFT JOIN order_margin o ON o.customer_id = e.customer_id AND o.is_night AND o.delivery_fee > 0
                                AND o.gmv - o.discount >= {OFFER_MIN_ORDER}
        WHERE e.experiment_group = 'control' AND c.city = ? GROUP BY e.customer_id""", [city]).fetchall()], float)
    customers = con.execute("SELECT count(*) FROM raw_customers WHERE city = ?", [city]).fetchone()[0]
    per_group = int(TEST_SHARE * customers)
    smallest = (norm.ppf(0.975) + norm.ppf(0.8)) * counts.std(ddof=1) * np.sqrt(2 / per_group) / counts.mean()
    assert support("d", "customers per group in the test", city) == per_group
    assert support("d", "smallest lift the test can detect (80% power, 5% two-sided)", city) == pytest.approx(100 * smallest, rel=1e-8)


@pytest.mark.parametrize("city", FEE_CITIES)
def test_e_fee_that_covers_the_store(city):
    fee = support("inputs", "night fee paid by the control group", "All cities")
    per_night, margin = SCENARIO.loc[city, "orders_per_store_night"], SCENARIO.loc[city, "margin_per_night_order"]
    # At the fee that covers the store, the store-night makes zero profit.
    needed = support("e", "night fee that covers the store if no order is lost", city)
    assert per_night * (margin + needed - fee) == pytest.approx(STORE_COST)
    # With the share of orders that can be lost at a trial fee, the store-night also makes zero profit.
    for trial in TRIAL_FEES:
        lost = support("e", f"share of night orders that can be lost at a fee of {trial}", city) / 100
        assert per_night * (1 - lost) * (margin + trial - fee) == pytest.approx(STORE_COST)



@pytest.mark.parametrize("city", FEE_CITIES)
def test_f_two_stores_instead_of_four(con, city):
    fee = support("inputs", "night fee paid by the control group", "All cities")
    stores = con.execute("SELECT count(DISTINCT store_id) FROM store_nights WHERE city = ?", [city]).fetchone()[0]
    assert support("f", "night stores now", city) == stores == 4
    # All fee-paid night orders of the city, spread over the store-nights that are left.
    orders = SCENARIO.loc[city, "scenario_night_orders"]
    nights_left = SCENARIO.loc[city, "store_nights"] * STORES_AFTER_CUT / stores
    per_night = support("f", f"night orders per store-night with {STORES_AFTER_CUT} stores, fee scenario", city)
    assert per_night == pytest.approx(orders / nights_left)
    for new_fee in (fee, RAISED_FEE):
        lost = support("f", f"share of fee-paid night orders that can be lost with {STORES_AFTER_CUT} stores at a fee of "
                            f"{new_fee:.0f}", city) / 100
        margin = SCENARIO.loc[city, "margin_per_night_order"] + new_fee - fee
        assert orders * (1 - lost) * margin == pytest.approx(nights_left * STORE_COST)

def test_experiment_by_city_counts_every_customer_and_night_order(con):
    assert BY_CITY["label"].str.startswith("exploratory").all()
    expected = con.execute("""
        SELECT c.city, e.experiment_group, count(DISTINCT e.customer_id), count(o.order_id)
        FROM raw_experiment_assignment e JOIN raw_customers c USING (customer_id)
        LEFT JOIN order_margin o ON o.customer_id = e.customer_id AND o.is_night
        GROUP BY ALL""").fetchall()
    for city, group, customers, orders in expected:
        assert BY_CITY.loc[city, f"assigned_{group}"] == customers
        assert BY_CITY.loc[city, f"night_orders_per_customer_{group}"] == pytest.approx(orders / customers)
    lift = 100 * (BY_CITY["night_orders_per_customer_free_delivery"] / BY_CITY["night_orders_per_customer_control"] - 1)
    assert BY_CITY["lift_pct"].tolist() == pytest.approx(lift.tolist())
    assert ((BY_CITY["lift_ci_low_pct"] < BY_CITY["lift_pct"]) & (BY_CITY["lift_pct"] < BY_CITY["lift_ci_high_pct"])).all()


def test_experiment_by_city_profit_equals_the_other_tables(con):
    breakeven = output("breakeven_by_city").set_index("city")
    for city, row in BY_CITY.iterrows():
        assert row["profit_per_store_night_today"] == pytest.approx(
            breakeven.loc[city, "contribution_margin_total"] / breakeven.loc[city, "store_nights"])
        assert row["profit_per_store_night_fee_scenario"] == SCENARIO.loc[city, "profit_per_store_night"]
        # Break-even lift: the control margin per night order over the free-delivery one.
        control, free = con.execute("""
            SELECT avg(margin_before_store) FILTER (WHERE experiment_group = 'control'),
                   avg(margin_before_store) FILTER (WHERE experiment_group = 'free_delivery')
            FROM order_margin WHERE is_night AND city = ?""", [city]).fetchone()
        assert row["break_even_lift_pct"] == pytest.approx(100 * (float(control) / float(free) - 1), rel=1e-6)
