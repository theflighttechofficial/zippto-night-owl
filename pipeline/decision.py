"""Numbers behind the CFO decision. Called by pipeline/build.py after pipeline/stats.py.

It makes two tables, which build.py saves in outputs/:
1. experiment_by_city: the experiment split by city. This is exploratory: the experiment was not planned
   per city, so these intervals are a guide and not a proof.
2. decision_support: one row per number the decision needs:
   a. the goods value whose goods margin equals the night fee,
   b. an offer of free night delivery above OFFER_MIN_ORDER in Bengaluru and Mumbai: how many paid night orders
      already qualify, and how many more of them it needs to pay for the lost fee,
   c. what an 8-week test of that offer costs in the worst case, if nobody orders more,
   d. the smallest lift such a test can detect,
   e. Gurugram and Hyderabad: the night fee that covers the stores, and how many orders they could lose
      at a fee of TRIAL_FEES.
   f. Gurugram and Hyderabad with STORES_AFTER_CUT night stores: how many fee-paid orders they could lose
      and still break even, at the current fee and at RAISED_FEE.
The night fee (25) is read from the data, and the cost figures from the costs table, so no cost is typed here.
"""

import numpy as np
import pandas as pd
from scipy.stats import norm

from pipeline import stats

# The decision's own values, kept in one place.
OFFER_MIN_ORDER = 600     # free night delivery for orders with gmv - discount of at least this
TRIAL_FEES = (75, 99)     # night fees first considered for Gurugram and Hyderabad (item e)
STORES_AFTER_CUT = 2      # night stores per city in Gurugram and Hyderabad after the cut (item f)
RAISED_FEE = 40           # night fee there if two stores still fall short (item f)
TEST_SHARE = 0.5          # the offer test gives free delivery to a random half of customers
POWER = 0.8               # chance that the test finds a lift of the size reported in d
OFFER_CITIES = ("Bengaluru", "Mumbai")
FEE_CITIES = ("Gurugram", "Hyderabad")
EXPLORATORY = "exploratory: the experiment was not planned per city"


def night_fee(con):
    """The fee the control group paid on night orders. It must be one value."""
    fees = con.execute("""SELECT DISTINCT CAST(delivery_fee AS DOUBLE) FROM order_margin
                          WHERE is_night AND experiment_group = 'control'""").fetchall()
    con.execute("INSERT INTO clean_checks SELECT '50_decision', 'control pays one night fee', ?, ?",
                [len(fees), len(fees) - 1])
    return fees[0][0]


def experiment_by_city(con, users):
    store_cost = float(con.execute("SELECT store_night_cost FROM costs").fetchone()[0])
    today = con.execute("""
        SELECT n.city, n.store_nights, coalesce(o.margin, 0) - n.cost AS profit
        FROM (SELECT city, count(*) AS store_nights, sum(store_night_cost) AS cost FROM store_nights GROUP BY city) n
        LEFT JOIN (SELECT city, sum(margin_before_store) AS margin FROM order_margin WHERE is_night GROUP BY city) o
          USING (city)""").df().set_index("city")
    scenario = con.execute("SELECT * FROM fee_scenario_by_city WHERE period = 'weeks 1-8'").df().set_index("city")
    orders = con.execute("""
        SELECT city, customer_id, experiment_group, CAST(margin_before_store AS DOUBLE) AS margin_before_store
        FROM order_margin WHERE is_night ORDER BY order_id""").df()

    rows = []
    for city, g in users.groupby("city"):
        t, c = g[g["experiment_group"] == "free_delivery"], g[g["experiment_group"] == "control"]
        night = stats.per_user_row("night_orders", "", t["night_orders"], c["night_orders"])
        margin = stats.per_user_row("night_margin", "", t["night_margin"], c["night_margin"])
        per_order, se_t, se_c = stats.per_order_row("margin", "", orders[orders["city"] == city], "margin_before_store")
        needed, needed_low, needed_high = stats.ratio_ci(per_order["control"], se_c, per_order["treatment"], se_t)
        nights = float(today.loc[city, "store_nights"])
        rows.append({
            "label": EXPLORATORY, "city": city,
            "assigned_free_delivery": len(t), "assigned_control": len(c),
            "night_orders_per_customer_free_delivery": night["treatment"],
            "night_orders_per_customer_control": night["control"],
            "lift_pct": night["lift_pct"], "lift_ci_low_pct": night["lift_ci_low_pct"],
            "lift_ci_high_pct": night["lift_ci_high_pct"], "lift_p_value": night["p_value"],
            "break_even_lift_pct": needed, "break_even_lift_ci_low_pct": needed_low,
            "break_even_lift_ci_high_pct": needed_high,
            "night_margin_per_customer_free_delivery": margin["treatment"],
            "night_margin_per_customer_control": margin["control"],
            "night_margin_difference": margin["difference"], "night_margin_diff_ci_low": margin["diff_ci_low"],
            "night_margin_diff_ci_high": margin["diff_ci_high"], "night_margin_p_value": margin["p_value"],
            "store_nights": nights,
            "profit_per_store_night_today": float(today.loc[city, "profit"]) / nights,
            "profit_per_store_night_fee_scenario": scenario.loc[city, "profit_per_store_night"],
            "fee_scenario_ci_low": scenario.loc[city, "profit_ci_low"],
            "fee_scenario_ci_high": scenario.loc[city, "profit_ci_high"],
            "store_night_cost": store_cost,
            "method": "per customer: Welch t-test, lift CI by delta method; break-even lift: margin per night order, "
                      "errors clustered by customer",
        })
    return pd.DataFrame(rows)


def decision_support(con, users, fee):
    goods_rate = float(con.execute("SELECT goods_margin_rate FROM costs").fetchone()[0])
    store_cost = float(con.execute("SELECT store_night_cost FROM costs").fetchone()[0])
    scenario = con.execute("SELECT * FROM fee_scenario_by_city WHERE period = 'weeks 1-8'").df().set_index("city")
    nights = dict(con.execute("SELECT city, count(*) FROM store_nights GROUP BY city").fetchall())
    stores = dict(con.execute("SELECT city, count(DISTINCT store_id) FROM store_nights GROUP BY city").fetchall())
    # Paid night orders: night orders since launch that paid the fee (the control group).
    paid = con.execute("""
        SELECT city, customer_id, CAST(gmv - discount AS DOUBLE) >= ? AS qualifies,
               CAST(margin_before_store AS DOUBLE) AS margin_before_store
        FROM order_margin WHERE is_night AND delivery_fee > 0""", [OFFER_MIN_ORDER]).df()

    rows = []

    def add(item, measure, city, value, unit):
        rows.append({"item": item, "measure": measure, "city": city, "value": float(value), "unit": unit})

    add("inputs", "night fee paid by the control group", "All cities", fee, "INR")
    add("inputs", "offer: minimum order (gmv - discount)", "All cities", OFFER_MIN_ORDER, "INR")
    add("a", "goods value whose goods margin equals the night fee", "All cities", fee / goods_rate, "INR")

    z = norm.ppf(0.975) + norm.ppf(POWER)
    for city in OFFER_CITIES:
        orders = paid[paid["city"] == city]
        qualifying = orders[orders["qualifies"]]
        share = len(qualifying) / len(orders)
        add("b", "paid night orders", city, len(orders), "orders")
        add("b", "paid night orders that already qualify", city, len(qualifying), "orders")
        add("b", "share of paid night orders that already qualify", city, 100 * share, "%")
        add("b", "margin before store cost per qualifying order", city, qualifying["margin_before_store"].mean(), "INR")
        # Free delivery takes the fee off every qualifying order; extra qualifying orders must earn it back.
        needed = fee / (qualifying["margin_before_store"] - fee).mean()
        add("b", "lift in qualifying orders needed to break even", city, 100 * needed, "%")

        per_night = scenario.loc[city, "orders_per_store_night"]
        add("c", "fee scenario: night orders per store-night", city, per_night, "orders")
        add("c", "store-nights in 8 weeks", city, nights[city], "store-nights")
        add("c", "worst-case cost of an 8-week test, nobody orders more", city,
            TEST_SHARE * share * per_night * fee * nights[city], "INR")

        # Baseline: qualifying paid night orders per control customer over the 8 weeks, zeros included.
        control = users[(users["city"] == city) & (users["experiment_group"] == "control")]["customer_id"]
        counts = qualifying["customer_id"].value_counts().reindex(control, fill_value=0).to_numpy(float)
        per_group = int(TEST_SHARE * (users["city"] == city).sum())
        smallest = z * counts.std(ddof=1) * np.sqrt(2 / per_group)
        add("d", "customers per group in the test", city, per_group, "customers")
        add("d", "qualifying night orders per customer, 8 weeks, paying the fee", city, counts.mean(), "orders per customer")
        add("d", "smallest lift the test can detect (80% power, 5% two-sided)", city, 100 * smallest / counts.mean(), "%")

    for city in FEE_CITIES:
        per_night, margin = scenario.loc[city, "orders_per_store_night"], scenario.loc[city, "margin_per_night_order"]
        # A higher fee adds the same amount to the margin of every order.
        add("e", "fee scenario: margin per night order at the current fee", city, margin, "INR")
        add("e", "fee scenario: night orders per store-night", city, per_night, "orders")
        add("e", "night fee that covers the store if no order is lost", city, fee + store_cost / per_night - margin, "INR")
        for trial in TRIAL_FEES:
            add("e", f"share of night orders that can be lost at a fee of {trial}", city,
                100 * (1 - store_cost / (per_night * (margin + trial - fee))), "%")

    for city in FEE_CITIES:
        # The same fee-paid orders go through fewer stores, so each store-night gets more of them.
        per_night = scenario.loc[city, "orders_per_store_night"] * stores[city] / STORES_AFTER_CUT
        margin = scenario.loc[city, "margin_per_night_order"]
        add("f", "night stores now", city, stores[city], "stores")
        add("f", f"night orders per store-night with {STORES_AFTER_CUT} stores, fee scenario", city, per_night, "orders")
        for new_fee in (fee, RAISED_FEE):
            add("f", f"share of fee-paid night orders that can be lost with {STORES_AFTER_CUT} stores at a fee of "
                     f"{new_fee:.0f}", city, 100 * (1 - store_cost / (per_night * (margin + new_fee - fee))), "%")
    return pd.DataFrame(rows)


def add_decision(con):
    users = con.execute("SELECT * FROM experiment_users ORDER BY customer_id").df()
    users[["night_margin"]] = users[["night_margin"]].astype(float)
    fee = night_fee(con)
    by_city = experiment_by_city(con, users)
    stats.save_table(con, "experiment_by_city", by_city)
    stats.save_table(con, "decision_support", decision_support(con, users, fee))

    con.execute("""
        INSERT INTO clean_checks
        SELECT '50_decision', 'city night orders add up to all night orders', count(*),
               CASE WHEN abs(sum(night_orders_per_customer_free_delivery * assigned_free_delivery
                                 + night_orders_per_customer_control * assigned_control)
                             - (SELECT count(*) FROM order_margin WHERE is_night)) < 0.01 THEN 0 ELSE 1 END
        FROM experiment_by_city""")
    con.execute("""
        INSERT INTO clean_checks
        SELECT '50_decision', 'profit per store-night today equals the break-even table', count(*),
               count(*) FILTER (WHERE abs(e.profit_per_store_night_today * e.store_nights - b.contribution_margin_total) > 0.01)
        FROM experiment_by_city e JOIN breakeven_by_city b USING (city)""")
