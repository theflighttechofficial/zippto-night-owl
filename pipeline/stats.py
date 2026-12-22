"""Experiment readout: did free night delivery work, and does it pay? Called by pipeline/build.py.

Rules used everywhere:
- Unit = the assigned customer. Every assigned customer counts, with zero if they never ordered
  (intention to treat). Only night AOV and margin per night order are per order.
- Period = the 8 weeks since launch. Margins are before the night store cost.
- Treatment = free_delivery group, control = control group. Lift = treatment / control - 1.

1. add_experiment reads the table experiment_users (sql/40_experiment_users.sql), runs the tests and
   creates one table per CSV file. It also adds checks to clean_checks, and build.py stops if one fails.
2. write_readout reads the saved CSV files and writes report/experiment_readout.md.
"""

import csv
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.proportion import confint_proportions_2indep, proportions_ztest

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs"

SEED = 2026
RESAMPLES = 2000
Z = stats.norm.ppf(0.975)  # 1.96, for 95% intervals
WEEKS = list(range(1, 9))
PRIMARY = "night_orders_per_user"


# ---------- small statistics helpers ----------

def mean_and_se(x):
    x = np.asarray(x, dtype=float)
    return x.mean(), x.std(ddof=1) / np.sqrt(len(x))


def ratio_ci(a, se_a, b, se_b):
    """a / b - 1 in %, with a 95% CI (delta method: the errors of a and b both move the ratio)."""
    se = np.sqrt(se_a**2 / b**2 + a**2 * se_b**2 / b**4)
    return 100 * (a / b - 1), 100 * (a / b - 1 - Z * se), 100 * (a / b - 1 + Z * se)


def welch(treatment, control):
    """Difference in means with a 95% CI and p-value. Welch does not assume equal spread in both groups."""
    test = stats.ttest_ind(np.asarray(treatment, float), np.asarray(control, float), equal_var=False)
    ci = test.confidence_interval(0.95)
    return {"difference": np.mean(treatment) - np.mean(control), "diff_ci_low": ci.low, "diff_ci_high": ci.high,
            "p_value": test.pvalue}


def bootstrap_lift_ci(treatment, control, seed=SEED, resamples=RESAMPLES):
    """95% CI of the lift: redraw the customers of each group with replacement, many times.

    Order counts are small whole numbers, so drawing n customers is the same as drawing how many
    of them have 0, 1, 2, ... orders. That is one multinomial draw, which is fast.
    """
    rng = np.random.default_rng(seed)
    means = []
    for x in (treatment, control):
        values, counts = np.unique(np.asarray(x), return_counts=True)
        draws = rng.multinomial(len(x), counts / len(x), size=resamples)
        means.append(draws @ values / len(x))
    return np.percentile(100 * (means[0] / means[1] - 1), [2.5, 97.5])


def per_user_row(metric, label, treatment, control, role="secondary"):
    """One result row for a metric measured per assigned customer."""
    (mt, st), (mc, sc) = mean_and_se(treatment), mean_and_se(control)
    lift, low, high = ratio_ci(mt, st, mc, sc)
    return {"metric": metric, "label": label, "role": role, "unit": "assigned customer",
            "n_treatment": len(treatment), "n_control": len(control), "treatment": mt, "control": mc,
            **welch(treatment, control), "lift_pct": lift, "lift_ci_low_pct": low, "lift_ci_high_pct": high,
            "method": "Welch t-test; lift CI by delta method"}


def per_order_row(metric, label, orders, column):
    """One result row per night order. Orders of one customer are alike, so errors are clustered by customer."""
    x = sm.add_constant((orders["experiment_group"] == "free_delivery").astype(float).to_numpy())
    fit = sm.OLS(orders[column].to_numpy(float), x).fit(
        cov_type="cluster", cov_kwds={"groups": pd.factorize(orders["customer_id"])[0]})
    control, difference = fit.params
    cov = fit.cov_params()
    se_control, se_treatment = np.sqrt(cov[0, 0]), np.sqrt(cov[0, 0] + 2 * cov[0, 1] + cov[1, 1])
    lift, low, high = ratio_ci(control + difference, se_treatment, control, se_control)
    row = {"metric": metric, "label": label, "role": "secondary", "unit": "night order (only people who ordered)",
           "n_treatment": int(x[:, 1].sum()), "n_control": int((1 - x[:, 1]).sum()),
           "treatment": control + difference, "control": control, "difference": difference,
           "diff_ci_low": fit.conf_int()[1][0], "diff_ci_high": fit.conf_int()[1][1], "p_value": fit.pvalues[1],
           "lift_pct": lift, "lift_ci_low_pct": low, "lift_ci_high_pct": high,
           "method": "OLS with standard errors clustered by customer; lift CI by delta method"}
    return row, se_treatment, se_control


# ---------- one function per output table ----------

def balance_table(t, c, orders):
    """Was the split fair, and did each group get the delivery fee it was meant to get?"""
    rows = []

    def add(check, item, treatment, control, std_difference=None, statistic=None, p_value=None, test=""):
        rows.append({"check": check, "item": item, "treatment": treatment, "control": control,
                     "std_difference": std_difference, "statistic": statistic, "p_value": p_value, "test": test})

    size = stats.chisquare([len(t), len(c)])
    add("group size", "assigned customers", len(t), len(c), None, size.statistic, size.pvalue, "chi-square against 50/50")

    # Average order value per customer, so that every customer is one independent value.
    aov = [g.loc[g["pre_orders"] > 0, "pre_gmv"] / g.loc[g["pre_orders"] > 0, "pre_orders"] for g in (t, c)]
    for item, a, b in [("orders per customer", t["pre_orders"], c["pre_orders"]),
                       ("average order value per customer who ordered", *aov)]:
        test = stats.ttest_ind(a, b, equal_var=False)
        spread = np.sqrt((a.var(ddof=1) + b.var(ddof=1)) / 2)
        add("before launch", item, a.mean(), b.mean(), (a.mean() - b.mean()) / spread, test.statistic, test.pvalue, "Welch t-test")

    cities = sorted(t["city"].unique())
    counts = np.array([[(g["city"] == city).sum() for city in cities] for g in (t, c)])
    city_test = stats.chi2_contingency(counts)
    add("city mix", "all 4 cities", None, None, None, city_test.statistic, city_test.pvalue, "chi-square")
    for city, a, b in zip(cities, *counts):
        add("city mix", f"% of customers in {city}", 100 * a / len(t), 100 * b / len(c))

    fees = [orders.loc[orders["experiment_group"] == g, "delivery_fee"] for g in ("free_delivery", "control")]
    add("compliance", "average delivery fee on night orders", *(f.mean() for f in fees))
    add("compliance", "% of night orders with no delivery fee", *(100 * (f == 0).mean() for f in fees))
    return pd.DataFrame(rows)


def effects_table(t, c, orders):
    rows = []

    # Share of customers with at least 1 night order.
    x, n = [(g["night_orders"] > 0).sum() for g in (t, c)], [len(t), len(c)]
    p = [x[0] / n[0], x[1] / n[1]]
    low, high = confint_proportions_2indep(x[0], n[0], x[1], n[1], method="wald")
    se = [np.sqrt(q * (1 - q) / m) for q, m in zip(p, n)]
    lift = ratio_ci(p[0], se[0], p[1], se[1])
    rows.append({"metric": "conversion_pct", "label": "% of customers with at least 1 night order", "role": "secondary",
                 "unit": "assigned customer", "n_treatment": n[0], "n_control": n[1],
                 "treatment": 100 * p[0], "control": 100 * p[1], "difference": 100 * (p[0] - p[1]),
                 "diff_ci_low": 100 * low, "diff_ci_high": 100 * high, "p_value": proportions_ztest(x, n)[1],
                 "lift_pct": lift[0], "lift_ci_low_pct": lift[1], "lift_ci_high_pct": lift[2],
                 "method": "two-proportion z-test; lift CI by delta method"})

    primary = per_user_row(PRIMARY, "night orders per customer", t["night_orders"], c["night_orders"], "primary")
    primary["lift_ci_low_pct"], primary["lift_ci_high_pct"] = bootstrap_lift_ci(t["night_orders"], c["night_orders"])
    primary["method"] = f"Welch t-test; lift CI by bootstrap, {RESAMPLES} resamples, seed {SEED}"
    rows.append(primary)

    rows.append(per_order_row("night_aov", "night average order value (INR)", orders, "gmv")[0])
    margin, se_t, se_c = per_order_row("margin_per_night_order", "margin per night order (INR)", orders, "margin_before_store")
    rows.append(margin)
    rows.append(per_user_row("night_margin_per_user", "night margin per customer (INR)", t["night_margin"], c["night_margin"]))
    rows.append(per_user_row("total_margin_per_user", "day and night margin per customer (INR)", t["total_margin"], c["total_margin"]))
    rows.append(per_user_row("day_orders_per_user", "day orders per customer", t["day_orders"], c["day_orders"]))

    # Trend: each customer gets the slope of their own 8 weekly counts, then the two groups are compared.
    weeks = np.array(WEEKS) - np.mean(WEEKS)
    slopes = [g[[f"night_week_{w}" for w in WEEKS]].to_numpy(float) @ weeks / (weeks**2).sum() for g in (t, c)]
    rows.append({"metric": "weekly_trend", "label": "weekly change in night orders per customer", "role": "secondary",
                 "unit": "assigned customer", "n_treatment": len(t), "n_control": len(c),
                 "treatment": slopes[0].mean(), "control": slopes[1].mean(), **welch(*slopes),
                 "method": "slope per customer, then Welch t-test"})

    # Holm makes the p-values stricter because several metrics are tested. The primary metric is kept out.
    secondary = [r for r in rows if r["role"] == "secondary"]
    for r, adjusted in zip(secondary, multipletests([r["p_value"] for r in secondary], method="holm")[1]):
        r["holm_p_value"] = adjusted

    # The lift at which free delivery earns the same night margin as charging the fee.
    needed, low, high = ratio_ci(margin["control"], se_c, margin["treatment"], se_t)
    rows.append({"metric": "break_even_lift", "label": "lift in night orders needed to pay for free delivery",
                 "role": "derived", "unit": "night order (only people who ordered)", "treatment": margin["treatment"],
                 "control": margin["control"], "lift_pct": needed, "lift_ci_low_pct": low, "lift_ci_high_pct": high,
                 "method": "control margin / free-delivery margin - 1; CI by delta method"})
    return pd.DataFrame(rows)


def weekly_table(t, c):
    rows = []
    periods = [(f"week {w}", [w]) for w in WEEKS] + [("weeks 1-4", WEEKS[:4]), ("weeks 5-8", WEEKS[4:])]
    for period, weeks in periods:
        a, b = (g[[f"night_week_{w}" for w in weeks]].sum(axis=1) for g in (t, c))
        (mt, st), (mc, sc) = mean_and_se(a), mean_and_se(b)
        lift, low, high = ratio_ci(mt, st, mc, sc)
        rows.append({"period": period, "orders_treatment": a.sum(), "orders_control": b.sum(),
                     "per_user_treatment": mt, "per_user_control": mc,
                     "lift_pct": lift, "lift_ci_low_pct": low, "lift_ci_high_pct": high})
    return pd.DataFrame(rows)


def simple_trend_row(weekly):
    """Straight line through the 8 weekly lifts. Only 8 points, so it is a second look and not the main test."""
    fit = stats.linregress(WEEKS, weekly["lift_pct"].iloc[:8])
    margin = stats.t.ppf(0.975, len(WEEKS) - 2) * fit.stderr
    return {"metric": "lift_trend_8_points", "label": "change in lift per week (percentage points)", "role": "check only",
            "unit": "week", "difference": fit.slope, "diff_ci_low": fit.slope - margin, "diff_ci_high": fit.slope + margin,
            "p_value": fit.pvalue, "method": "linear regression on 8 weekly lifts"}


def spillover_table(users, effects):
    rows = []

    def add(part, measure, value, low=None, high=None, p_value=None, n=None):
        rows.append({"part": part, "measure": measure, "value": value, "ci_low": low, "ci_high": high,
                     "p_value": p_value, "customers": n})

    day = effects.set_index("metric").loc["day_orders_per_user"]
    part = "causal (random groups)"
    add(part, "day orders per customer, free delivery", day["treatment"], n=day["n_treatment"])
    add(part, "day orders per customer, control", day["control"], n=day["n_control"])
    add(part, "difference", day["difference"], day["diff_ci_low"], day["diff_ci_high"], day["p_value"])
    add(part, "lift %", day["lift_pct"], day["lift_ci_low_pct"], day["lift_ci_high_pct"])

    part = "correlation, not cause (customers chose to order at night)"
    changes = []
    for name, g in [("with a night order", users[users["night_orders"] > 0]), ("without a night order", users[users["night_orders"] == 0])]:
        before, after = g["pre_orders"] / len(WEEKS), g["day_orders"] / len(WEEKS)
        add(part, f"day orders per week before launch, customers {name}", before.mean(), n=len(g))
        add(part, f"day orders per week after launch, customers {name}", after.mean(), n=len(g))
        changes.append(after - before)
    did = welch(*changes)
    add(part, "difference in differences", did["difference"], did["diff_ci_low"], did["diff_ci_high"], did["p_value"])
    return pd.DataFrame(rows)


def fee_scenario_table(con, users):
    """If everyone paid the night fee: control customers of a city stand in for all customers of that city."""
    nightly_cost = float(con.execute("SELECT store_night_cost FROM costs").fetchone()[0])
    rows = []
    for period, first_week in [("weeks 1-8", 9), ("weeks 7-8", 15)]:
        store_nights = dict(con.execute("""
            SELECT city, count(*) FROM store_nights
            WHERE date_diff('day', DATE '2026-08-03', night) // 7 + 1 >= ? GROUP BY city""", [first_week]).fetchall())
        cities = []
        for city, g in users.groupby("city"):
            control = g[g["experiment_group"] == "control"]
            orders = control["night_orders"] if first_week == 9 else control["night_week_7"] + control["night_week_8"]
            margin = control["night_margin"] if first_week == 9 else control["night_margin_weeks_7_8"]
            mean, se = mean_and_se(margin)
            cities.append({"city": city, "store_nights": store_nights[city], "assigned_customers": len(g),
                           "control_customers": len(control), "control_night_orders": orders.sum(),
                           "scenario_night_orders": orders.mean() * len(g), "margin": mean * len(g), "se": se * len(g)})
        total = pd.DataFrame(cities).drop(columns="city").sum().to_dict()
        total.update(city="All cities", se=np.sqrt(sum(r["se"]**2 for r in cities)))
        for r in cities + [total]:
            margin, se, nights = r.pop("margin"), r.pop("se"), r["store_nights"]
            per_order = margin / r["scenario_night_orders"]
            rows.append({"label": "scenario, not a measured result", "period": period, **r,
                         "margin_per_night_order": per_order,
                         "orders_per_store_night": r["scenario_night_orders"] / nights,
                         "breakeven_orders_per_store_night": nightly_cost / per_order,
                         "profit_per_store_night": margin / nights - nightly_cost,
                         "profit_ci_low": (margin - Z * se) / nights - nightly_cost,
                         "profit_ci_high": (margin + Z * se) / nights - nightly_cost})
    return pd.DataFrame(rows)


# ---------- called by build.py ----------

def save_table(con, name, df):
    """Keeps 10 significant digits, so tiny floating-point differences do not change the CSV files."""
    df = df.copy()
    for column in df.select_dtypes("float"):
        df[column] = [float(f"{v:.10g}") for v in df[column]]
    df.insert(0, "row_no", range(1, len(df) + 1))
    con.register("df_view", df)
    con.execute(f"CREATE TABLE {name} AS SELECT * FROM df_view")
    con.unregister("df_view")


def add_experiment(con):
    users = con.execute("SELECT * FROM experiment_users ORDER BY customer_id").df()
    users[["pre_gmv", "night_margin", "total_margin", "night_margin_weeks_7_8"]] = \
        users[["pre_gmv", "night_margin", "total_margin", "night_margin_weeks_7_8"]].astype(float)
    orders = con.execute("""
        SELECT customer_id, experiment_group, CAST(gmv AS DOUBLE) AS gmv, CAST(delivery_fee AS DOUBLE) AS delivery_fee,
               CAST(margin_before_store AS DOUBLE) AS margin_before_store
        FROM order_margin WHERE is_night AND since_launch ORDER BY order_id""").df()
    t, c = users[users["experiment_group"] == "free_delivery"], users[users["experiment_group"] == "control"]

    weekly = weekly_table(t, c)
    effects = effects_table(t, c, orders)
    effects = pd.concat([effects, pd.DataFrame([simple_trend_row(weekly)])], ignore_index=True)
    save_table(con, "experiment_balance", balance_table(t, c, orders))
    save_table(con, "experiment", effects)
    save_table(con, "experiment_weekly", weekly)
    save_table(con, "night_day_spillover", spillover_table(users, effects))
    save_table(con, "fee_scenario_by_city", fee_scenario_table(con, users))

    con.execute("""
        INSERT INTO clean_checks
        SELECT '40_experiment', 'night orders per customer equal the answer to Q12', count(*),
               3 - count(*) FILTER (WHERE abs(a.value - CASE a.part WHEN 'free_delivery' THEN e.treatment
                                                                    WHEN 'control' THEN e.control ELSE e.lift_pct END) < 1e-6)
        FROM answers a, experiment e WHERE a.q_id = 'Q12' AND e.metric = ?""", [PRIMARY])

    # The sentences in the readout are fixed text, so each conclusion is checked against the results here.
    for claim, condition in READOUT_CLAIMS.items():
        con.execute("""
            INSERT INTO clean_checks
            WITH e AS (SELECT * FROM experiment), w AS (SELECT * FROM experiment_weekly),
                 s AS (SELECT * FROM fee_scenario_by_city WHERE period = 'weeks 1-8')
            SELECT '40_experiment', 'readout claim: ' || ?, 1, CASE WHEN """ + condition + " THEN 0 ELSE 1 END", [claim])


READOUT_CLAIMS = {
    "free delivery raised night orders per customer":
        "(SELECT lift_ci_low_pct > 0 FROM e WHERE metric = 'night_orders_per_user')",
    "the lift is below break-even":
        """(SELECT lift_ci_high_pct FROM e WHERE metric = 'night_orders_per_user')
           < (SELECT lift_ci_low_pct FROM e WHERE metric = 'break_even_lift')""",
    "night margin per customer is lower with free delivery":
        "(SELECT diff_ci_high < 0 AND holm_p_value < 0.05 FROM e WHERE metric = 'night_margin_per_user')",
    "margin per night order is lower with free delivery":
        "(SELECT diff_ci_high < 0 AND holm_p_value < 0.05 FROM e WHERE metric = 'margin_per_night_order')",
    "the lift got smaller over the 8 weeks":
        "(SELECT diff_ci_high < 0 AND holm_p_value < 0.05 FROM e WHERE metric = 'weekly_trend')",
    "the week 8 interval includes zero":
        "(SELECT lift_ci_low_pct < 0 AND lift_ci_high_pct > 0 FROM w WHERE period = 'week 8')",
    "no clear change in conversion, night order value or day orders":
        """(SELECT bool_and(holm_p_value > 0.05) FROM e
            WHERE metric IN ('conversion_pct', 'night_aov', 'day_orders_per_user'))""",
    "total margin per customer is not proven lower after the Holm correction":
        "(SELECT diff_ci_high < 0 AND holm_p_value > 0.05 FROM e WHERE metric = 'total_margin_per_user')",
    "scenario: Bengaluru above zero, Mumbai unclear, Gurugram and Hyderabad below zero":
        """(SELECT bool_and(CASE city WHEN 'Bengaluru' THEN profit_ci_low > 0
                                      WHEN 'Mumbai' THEN profit_ci_low < 0 AND profit_ci_high > 0
                                      ELSE profit_ci_high < 0 END) FROM s)""",
}


# ---------- the written readout ----------

def read_output(name):
    with open(OUT / f"{name}.csv", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


# Numbers are written as on the dashboard: thousands grouping and the minus sign −, not the hyphen -.
# An empty CSV cell stays empty.

def num(text, decimals=2):
    return "" if text == "" else f"{float(text):,.{decimals}f}".replace("-", "−")


def rupees(text):
    """₹ with 2 decimals, and the minus sign before the ₹: −₹24.73."""
    if text == "":
        return ""
    value = float(text)
    return f"{'−' if round(value, 2) < 0 else ''}₹{abs(value):,.2f}"


def pct(text):
    """A percentage with 2 decimals: 14.85%."""
    return "" if text == "" else f"{num(text)}%"


def per_customer(text):
    """Orders per customer keep 4 decimals: 0.7467."""
    return num(text, 4)


def p_text(text):
    if not text:
        return ""
    return "< 0.0001" if float(text) < 0.0001 else f"{float(text):.4f}"


def interval(row, low, high, to_text=num):
    return f"{to_text(row[low])} to {to_text(row[high])}"


def lift_text(row):
    return f"{pct(row['lift_pct'])} (95% CI {interval(row, 'lift_ci_low_pct', 'lift_ci_high_pct', pct)})"


def value_text(row):
    """How a metric of the results table is written, read from its label as the dashboard does."""
    return rupees if "(INR)" in row["label"] else pct if row["label"].startswith("%") else per_customer


def difference_text(row):
    """The difference and its 95% CI. Two percentages differ by percentage points, so that one gets no % sign."""
    to_text = value_text(row)
    if to_text is pct:
        return f"{num(row['difference'])} percentage points ({interval(row, 'diff_ci_low', 'diff_ci_high')})"
    return f"{to_text(row['difference'])} ({interval(row, 'diff_ci_low', 'diff_ci_high', to_text)})"


def markdown_table(header, rows):
    return ["| " + " | ".join(header) + " |", "|" + "---|" * len(header), *("| " + " | ".join(r) + " |" for r in rows), ""]


def write_readout():
    effects = {r["metric"]: r for r in read_output("experiment")}
    weekly = {r["period"]: r for r in read_output("experiment_weekly")}
    balance = read_output("experiment_balance")
    spill = {r["measure"]: r for r in read_output("night_day_spillover")}
    scenario = read_output("fee_scenario_by_city")
    primary, needed, trend = effects[PRIMARY], effects["break_even_lift"], effects["weekly_trend"]
    night, total, day = effects["night_margin_per_user"], effects["total_margin_per_user"], effects["day_orders_per_user"]
    simple, did = effects["lift_trend_8_points"], spill["difference in differences"]
    tested = [r for r in effects.values() if r["role"] in ("primary", "secondary")]
    size, pre_orders, pre_aov, city = balance[:4]
    fee, no_fee = [r for r in balance if r["check"] == "compliance"]

    def diff(row, to_text=num):
        return interval(row, "diff_ci_low", "diff_ci_high", to_text)

    def lower(row):
        """A negative rupee difference written as a drop, so the sign is not said twice."""
        drop = {name: -float(row[name]) for name in ("difference", "diff_ci_low", "diff_ci_high")}
        return f"{rupees(drop['difference'])} (95% CI {rupees(drop['diff_ci_high'])} to {rupees(drop['diff_ci_low'])})"

    lines = [
        "# Experiment readout: free night delivery", "",
        "Written by `python -m pipeline.build` from the CSV files in `outputs/`. Do not edit by hand.", "",
        f"**Free delivery raised night orders per customer by {lift_text(primary)}. It needed "
        f"{pct(needed['lift_pct'])} to pay for itself, so it lost night margin. The lift also got smaller over the 8 weeks.**", "",
        "How it was measured: every assigned customer counts, with zero if they never ordered (intention to treat). "
        "The period is the 8 weeks since launch. Margins are in INR, before the night store cost, and leave refunds out.", "",
        "## Was the test fair?", "",
        f"- **Group sizes:** {num(size['treatment'], 0)} free delivery and {num(size['control'], 0)} control. "
        f"That fits a 50/50 split (p = {p_text(size['p_value'])}).",
        f"- **Orders before launch:** {per_customer(pre_orders['treatment'])} and {per_customer(pre_orders['control'])} per customer "
        f"(standardised difference {num(pre_orders['std_difference'], 4)}, p = {p_text(pre_orders['p_value'])}).",
        f"- **Order value before launch:** {rupees(pre_aov['treatment'])} and {rupees(pre_aov['control'])} "
        f"(standardised difference {num(pre_aov['std_difference'], 4)}, p = {p_text(pre_aov['p_value'])}).",
        f"- **City mix:** no clear difference (p = {p_text(city['p_value'])}).",
        f"- **Delivery fee on night orders:** {rupees(fee['treatment'])} on average for free delivery and {rupees(fee['control'])} "
        f"for control. {pct(no_fee['treatment'])} and {pct(no_fee['control'])} of orders had no fee, so each group got what it was "
        "assigned.", "",
        "## Results", "",
        *markdown_table(["Metric", "Free delivery", "Control", "Difference (95% CI)", "Lift (95% CI)", "p", "Holm p"],
                        [[r["label"] + (" **(primary)**" if r["role"] == "primary" else ""), value_text(r)(r["treatment"]),
                          value_text(r)(r["control"]), difference_text(r), lift_text(r) if r["lift_pct"] else "not used",
                          p_text(r["p_value"]), p_text(r["holm_p_value"]) or "primary"] for r in tested]),
        "Night order value and margin per night order compare only people who ordered, so they are not a clean comparison of the "
        "two random groups. Their errors are clustered by customer, because one customer can place many orders.", "",
        "## Does it pay?", "",
        f"A night order earns {rupees(needed['control'])} with the fee and {rupees(needed['treatment'])} without it. Free delivery therefore needs "
        f"{lift_text(needed)} more night orders to earn the same night margin. The measured lift is {lift_text(primary)}, far below that.", "",
        "## Did the effect last?", "",
        *markdown_table(["Period", "Night orders, free delivery", "Night orders, control", "Lift (95% CI)"],
                        [[r["period"], num(r["orders_treatment"], 0), num(r["orders_control"], 0), lift_text(r)] for r in weekly.values()]),
        f"- **Main test, per customer:** weekly night orders changed by {per_customer(trend['treatment'])} per week with free delivery "
        f"and by {per_customer(trend['control'])} in control (difference {per_customer(trend['difference'])}, "
        f"95% CI {diff(trend, per_customer)}, p {p_text(trend['p_value'])}).",
        f"- **Second look, 8 weekly points only:** the lift changed by {num(simple['difference'])} percentage points per week "
        f"(95% CI {diff(simple)}). Eight points are few, so this only supports the main test.",
        f"- **Week 8:** the estimate is {pct(weekly['week 8']['lift_pct'])}, and its interval allows anything from "
        f"{interval(weekly['week 8'], 'lift_ci_low_pct', 'lift_ci_high_pct', pct)}. "
        "Slightly fewer orders, no effect and slightly more orders all fit the data.", "",
        "## Bonus 1: do night users order more in the day too?", "",
        f"- **Cause (random groups):** {per_customer(day['treatment'])} day orders per customer with free delivery and "
        f"{per_customer(day['control'])} in control. The lift is {lift_text(day)}, so there is no clear effect.",
        f"- **Correlation, not cause:** customers who ordered at night changed their day orders by {per_customer(did['value'])} per week "
        f"compared with those who did not (95% CI {interval(did, 'ci_low', 'ci_high', per_customer)}, p = {p_text(did['p_value'])}). "
        "These customers chose to order at night, "
        "so this cannot show what night delivery causes.", "",
        "## Scenario by city: everyone pays the night fee", "",
        "**This is a scenario, not a measured result.** It assumes all customers of a city would order like its control customers.", "",
        *markdown_table(["Period", "City", "Orders per store-night", "Break-even", "Profit per store-night, INR (95% CI)"],
                        [[r["period"], r["city"], num(r["orders_per_store_night"], 1), num(r["breakeven_orders_per_store_night"], 1),
                          f"{rupees(r['profit_per_store_night'])} ({interval(r, 'profit_ci_low', 'profit_ci_high', rupees)})"]
                         for r in scenario]),
        "Over all 8 weeks, Bengaluru would cover its store cost, Gurugram and Hyderabad would not, and Mumbai is too close to call.", "",
        "## Several metrics were tested", "",
        f"{len(tested)} metrics were tested. The primary one is night orders per assigned customer, because question 12 asks for it. "
        f"Its result was already known when this readout was planned, so it was not fixed in advance. The other {len(tested) - 1} have "
        "Holm-adjusted p-values. The weekly intervals and the balance checks are not adjusted.", "",
        "## What is proven", "",
        "- Free delivery raised night orders per customer over the 8 weeks.",
        f"- It lowered night margin per customer, by {lower(night)}, before store cost.",
        "- The lift was far too small to replace the lost fee.",
        "- The lift got smaller during the 8 weeks.", "",
        "## What is not proven", "",
        f"- **That more people tried night delivery.** Conversion was {pct(effects['conversion_pct']['treatment'])} against "
        f"{pct(effects['conversion_pct']['control'])}, which is no clear change.",
        f"- **That total margin fell.** Day and night margin per customer was lower by {lower(total)}, "
        f"but the p-value is {p_text(total['holm_p_value'])} after the Holm correction.",
        "- **That free delivery changes day orders or night order value.**",
        "- **What the lift is after week 8.** The week 8 interval is wide, and there is no later data.",
        "- **The fee scenario.** Nobody who had free delivery was moved back to paying.", "",
        "## How this result could be wrong", "",
        "1. **The average hides the change over time.** The 8-week lift mixes a strong start with weaker later weeks, so it probably overstates the lasting effect.",
        "2. **The groups may affect each other.** They share stores and riders, and people in one household can be in both groups. Extra free orders could slow down control orders.",
        "3. **We did not see how customers were assigned.** The checks show no imbalance, but they cannot rule out a difference in something we do not have.",
        "4. **Margin depends on its definition.** Refunds and the night store cost are left out here. The rider cost is one fixed amount per order for each hour, not the real cost of each trip.",
        "5. **The scenario may be too hopeful.** Customers who got used to free delivery may order less than control customers once the fee returns.",
        "6. **Per-order results compare people who chose to order.** Free delivery may attract a different kind of order, so these are not clean causal effects.",
    ]
    (ROOT / "report" / "experiment_readout.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
