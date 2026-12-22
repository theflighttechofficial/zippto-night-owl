"""Checks the dashboard: it runs the real page and compares what the page shows with the data.

The expected numbers come from outputs/*.csv or from SQL written in this file, never from app/queries.py.
Every test opens its own page with open_app. That function also fails if the page shows an error.
"""

import json
import re
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parent.parent
APP = str(ROOT / "app" / "streamlit_app.py")  # a relative path would start from this file
CITIES = ["Bengaluru", "Gurugram", "Hyderabad", "Mumbai"]
SINCE_LAUNCH = "ts_ist >= '2026-09-28'"
BAND_LABELS = {"00-04": "00–04<br>(night)", "04-06": "04–06", "06-12": "06–12", "12-17": "12–17", "17-22": "17–22",
               "22-24": "22–24"}
ORDERS = "(SELECT m.*, d.on_time FROM order_margin m LEFT JOIN orders_delivered d ON d.order_id = m.order_id)"


def open_app(weeks=None, **pills):
    at = AppTest.from_file(APP, default_timeout=60).run()
    for key, chosen in pills.items():
        at.pills(key=key).set_value(chosen)
    if weeks:
        at.select_slider(key="weeks").set_range(*weeks)
    return check(at.run())


def check(at):
    # A broken tab is caught by the page and shown as an error box, so both lists must be empty.
    assert not at.exception and not at.error
    return at


def output(name):
    return pd.read_csv(ROOT / "outputs" / f"{name}.csv")


def number(text):
    """Reads '−₹21.52', '₹9.70 crore', '173,726' or '85.72%' back as a number."""
    value = float(re.sub(r"[₹,%]| crore", "", text).replace("−", "-"))
    return value * 1e7 if "crore" in text else value


def assert_shown(text, expected):
    """The text on the page must be the expected number, rounded to the 2 decimals that the page shows."""
    if expected is None:
        assert text == "n/a"
    else:
        assert abs(number(text) - float(expected)) <= (0.005 * 1e7 if "crore" in text else 0.005) + 1e-6


def kpis(at):
    return {metric.label: metric.value for metric in at.metric}


def chart(at, key):
    """The data that a Plotly chart draws."""
    return json.loads(next(c.proto.spec for c in at.get("plotly_chart") if c.key == key))["data"]


def drawn(at, key):
    """Label and value of every bar of a chart, over all its colours."""
    return {label: value for bars in chart(at, key) for label, value in zip(bars["x"], bars["y"])}


def page_text(at):
    return "\n".join(element.value for element in [*at.markdown, *at.caption, *at.info])


# ---------- the default view equals the report ----------

def test_default_view_equals_the_answers():
    at = open_app()
    answers = output("answers").set_index(["q_id", "part"])["value"]
    table = at.table[0].value
    for q_id, row in (("Q4", "AOV"), ("Q5", "On time"), ("Q6", "Margin per order")):
        assert_shown(table.loc[row, "Night orders"], answers[q_id, "night"])
        assert_shown(table.loc[row, "Day orders"], answers[q_id, "day"])
    assert_shown(kpis(at)["Night repeat rate"], answers["Q8", "night"])
    assert f"loses ₹{-answers['Q6', 'night']:.2f}" in page_text(at)
    assert f"makes ₹{answers['Q6', 'day']:.2f}" in page_text(at)


def test_default_break_even_equals_the_pipeline():
    actual, needed = chart(open_app(), "breakeven")
    expected = output("breakeven_by_city").set_index("city")
    assert actual["x"] == needed["x"] == CITIES
    assert actual["y"] == pytest.approx(expected.loc[CITIES, "actual_orders_per_store_night"].tolist(), abs=1e-6)
    assert needed["y"] == pytest.approx(expected.loc[CITIES, "breakeven_orders_per_store_night"].tolist(), abs=1e-6)


def test_default_charts_equal_the_pipeline(con):
    at = open_app()
    steps = output("margin_waterfall").set_index("step")
    names = ["goods_margin", "delivery_fee", "rider_cost", "packaging_cost", "night_store_cost", "contribution_margin"]
    for kind in ("night", "day"):
        assert chart(at, f"waterfall_{kind}")[0]["x"] == pytest.approx(steps.loc[names, f"{kind}_per_order"].tolist(), abs=1e-6)

    cities = output("breakeven_by_city").set_index("city")["contribution_margin_per_order"]
    assert drawn(at, "margin_by_city") == pytest.approx({city: cities[city] for city in CITIES}, abs=1e-6)

    bands = output("margin_by_band_city").groupby("hour_band")[["orders", "contribution_margin_total"]].sum()
    margins = (bands["contribution_margin_total"] / bands["orders"]).fillna(0)  # 04-06 has no orders and no bar
    assert sorted(drawn(at, "orders_by_band").values()) == sorted(bands["orders"])
    assert drawn(at, "margin_by_band") == pytest.approx({BAND_LABELS[band]: value for band, value in margins.items()}, abs=1e-6)

    for line in chart(at, "margin_by_week"):
        hours = "hour(ts_ist) < 4" if line["name"] == "Night" else "hour(ts_ist) >= 4"
        weekly = con.execute(f"""SELECT avg(contribution_margin) FROM {ORDERS} WHERE {SINCE_LAUNCH} AND {hours}
                                 GROUP BY date_trunc('week', ts_ist) ORDER BY date_trunc('week', ts_ist)""").fetchall()
        assert line["x"] == list(range(9, 17))
        assert line["y"] == pytest.approx([value for (value,) in weekly])


# ---------- the filters ----------

CASES = {
    "city": ({"cities": ["Mumbai"]}, f"city = 'Mumbai' AND {SINCE_LAUNCH}"),
    "hour band": ({"bands": ["00-04", "22-24"]}, f"(hour(ts_ist) < 4 OR hour(ts_ist) >= 22) AND {SINCE_LAUNCH}"),
    "group": ({"groups": ["control"]}, f"experiment_group = 'control' AND {SINCE_LAUNCH}"),
    "weeks": ({"weeks": (3, 10)}, "ts_ist >= '2026-08-17' AND ts_ist < '2026-10-12'"),
    "two cities, night only": ({"cities": ["Hyderabad", "Gurugram"], "bands": ["00-04"]},
                               f"city IN ('Gurugram', 'Hyderabad') AND hour(ts_ist) < 4 AND {SINCE_LAUNCH}"),
    "all four": ({"cities": ["Bengaluru"], "bands": ["17-22", "00-04"], "groups": ["free_delivery"], "weeks": (12, 14)},
                 "city = 'Bengaluru' AND hour(ts_ist) IN (0, 1, 2, 3, 17, 18, 19, 20, 21) AND experiment_group = 'free_delivery' "
                 "AND ts_ist >= '2026-10-19' AND ts_ist < '2026-11-09'"),
}


def expected_measures(con, where):
    """The 6 measures, in the order of the page. Repeat rate: customers with 2+ of these orders / customers with 1+."""
    orders, *others = con.execute(f"""
        SELECT count(*), sum(gmv), avg(gmv), avg(contribution_margin),
               (SELECT 100 * avg((n > 1)::INT) FROM (SELECT count(*) AS n FROM {ORDERS} WHERE {where} GROUP BY customer_id)),
               100 * avg(on_time::INT)
        FROM {ORDERS} WHERE {where}""").fetchone()
    return [orders or None, *others]  # the page shows n/a when there are no orders


@pytest.mark.parametrize("filters, where", CASES.values(), ids=CASES.keys())
def test_filters_equal_separate_sql(con, filters, where):
    at = open_app(**filters)
    everything, night, day = [expected_measures(con, f"({where}) AND {hours}")
                              for hours in ("true", "hour(ts_ist) < 4", "hour(ts_ist) >= 4")]
    everything[4] = night[4]  # the KPI row shows the repeat rate of night orders
    shown = [metric.value for metric in at.metric]
    table = at.table[0].value
    for page, expected in ((shown, everything), (table["Night orders"], night), (table["Day orders"], day)):
        assert len(page) == 6
        for text, value in zip(page, expected):
            assert_shown(text, value)

    # The charts and the drill-down follow the same filters.
    assert sum(sum(bars["y"]) for bars in chart(at, "orders_by_band")) == everything[0]
    city = at.selectbox(key="city").value
    assert at.dataframe[0].value["orders"].sum() == expected_measures(con, f"({where}) AND city = '{city}'")[0]


def test_break_even_follows_only_city_and_week(con):
    default = [bars["y"] for bars in chart(open_app(), "breakeven")]
    assert [bars["y"] for bars in chart(open_app(bands=["06-12"], groups=["control"]), "breakeven")] == default

    actual, needed = chart(open_app(cities=["Mumbai"], weeks=(7, 10)), "breakeven")
    expected_actual, expected_needed = con.execute(f"""
        SELECT n.orders / n.store_nights, n.cost / n.store_nights / m.margin
        FROM (SELECT sum(night_orders) AS orders, count(*) AS store_nights, sum(store_night_cost) AS cost
              FROM store_nights WHERE city = 'Mumbai' AND night < '2026-10-12') n,
             (SELECT avg(margin_before_store) AS margin FROM {ORDERS}
              WHERE city = 'Mumbai' AND hour(ts_ist) < 4 AND ts_ist < '2026-10-12') m""").fetchone()
    assert (actual["y"], needed["y"]) == (pytest.approx([expected_actual]), pytest.approx([expected_needed]))


@pytest.mark.parametrize("filters", [{"cities": []}, {"bands": []}, {"groups": []}, {"bands": ["04-06"]}],
                         ids=["no city", "no hour band", "no group", "04-06 only"])
def test_nothing_to_show_gives_a_message(filters):
    at = open_app(**filters)
    assert not at.metric
    assert "No orders match these filters" in page_text(at)


def test_weeks_before_launch_have_no_night_orders():
    at = open_app(weeks=(1, 8))
    assert kpis(at)["Night repeat rate"] == "n/a"
    assert "There are no night orders and a day order" in page_text(at)
    assert "breakeven" not in [c.key for c in at.get("plotly_chart")]


def test_buttons_change_the_filters():
    at = open_app(cities=["Mumbai"], bands=["00-04"])
    all_weeks, reset = at.sidebar.button
    check(all_weeks.click().run())
    assert at.select_slider(key="weeks").value == (1, 16)
    assert at.pills(key="cities").value == ["Mumbai"]
    check(reset.click().run())
    assert at.select_slider(key="weeks").value == (9, 16)
    assert at.pills(key="cities").value == CITIES
    assert ("**Filters:** all cities · all hour bands · all experiment groups · weeks 9 to 16 (28 Sep to 22 Nov 2026)"
            in page_text(at))


# ---------- drill-down ----------

def test_stores_add_up_to_cities_and_cities_to_the_kpis(con):
    at = open_app()
    shown, totals = kpis(at), {"orders": 0, "gmv": 0, "margin": 0}
    for city in CITIES:
        check(at.selectbox(key="city").set_value(city).run())
        stores = at.dataframe[0].value
        expected = con.execute(f"SELECT count(*), sum(gmv), sum(contribution_margin) FROM {ORDERS} "
                               f"WHERE city = '{city}' AND {SINCE_LAUNCH}").fetchone()
        for column, value in zip(totals, expected):
            assert stores[column].sum() == pytest.approx(float(value))
            totals[column] += stores[column].sum()
    assert totals["orders"] == number(shown["Orders"])
    assert_shown(shown["GMV"], totals["gmv"])
    assert_shown(shown["Margin per order"], totals["margin"] / totals["orders"])


def test_orders_come_50_per_page_with_every_margin_step(con):
    at = open_app(cities=["Gurugram"], bands=["00-04"])
    store = at.selectbox(key="store").value
    ids = [row[0] for row in con.execute(f"SELECT order_id FROM {ORDERS} WHERE store_id = '{store}' AND hour(ts_ist) < 4 "
                                         "ORDER BY ts_ist, order_id").fetchall()]
    last = -(-len(ids) // 50)
    for page in (1, 2, last):
        check(at.pagination[0].set_value(page).run())
        orders = at.dataframe[1].value
        assert orders["order_id"].tolist() == ids[(page - 1) * 50:page * 50]
    steps = (orders["goods_margin"] + orders["delivery_fee"] - orders["rider_cost"] - orders["packaging_cost"]
             - orders["store_cost_alloc"])
    assert steps.tolist() == pytest.approx(orders["contribution_margin"].tolist())
    assert set(orders["experiment_group"]) == {"Free delivery", "Control"}

    # A selection with fewer pages must not leave the reader on a page that no longer exists.
    check(at.select_slider(key="weeks").set_range(9, 9).run())
    assert len(at.dataframe[1].value) > 0


def test_numbers_group_digits_in_threes_with_the_minus_first(con):
    """The brief's style: 316,981 and ₹265,379.95. Totals of 1 crore or more stay in crore."""
    at = open_app(cities=["Gurugram"], bands=["00-04"])
    loss = output("breakeven_by_city").set_index("city").loc["Gurugram", "contribution_margin_total"]
    assert -265_380.5 < loss < -265_379.5
    assert "total contribution margin −₹265,379.95" in page_text(at)

    orders, gmv, *_ = expected_measures(con, SINCE_LAUNCH)
    assert orders >= 100_000 and gmv >= 1e7  # big enough that the Indian style (1,73,726) would look different
    at = open_app()
    assert kpis(at)["Orders"] == f"{orders:,}"
    assert kpis(at)["GMV"] == f"₹{float(gmv) / 1e7:.2f} crore"

    # The Answers tab writes full amounts, so they match report/answer_table.md.
    answers = output("answers").set_index(["q_id", "part"])["value"]
    assert f"{answers['Q1', 'all']:,.0f} orders" in page_text(at)
    assert f"Bengaluru ₹{answers['Q2', 'Bengaluru']:,.2f}" in page_text(at)


# ---------- tabs that ignore the filters ----------

def test_experiment_shows_the_pipeline_results():
    default, filtered = open_app(), open_app(cities=["Mumbai"], weeks=(1, 3))
    table = default.table[1].value
    assert table.equals(filtered.table[1].value)

    results = output("experiment")
    results = results[results["role"].isin(["primary", "secondary"])]
    assert len(table) == len(results)
    for shown, (_, row) in zip(table["Holm p-value"], results.iterrows()):
        p = row["p_value"] if row["role"] == "primary" else row["holm_p_value"]
        assert shown == ("< 0.0001" if p < 0.0001 else f"{p:.4f}")
    for shown, (_, row) in zip(table["Lift (95% CI)"], results.iterrows()):
        if pd.notna(row["lift_pct"]):
            expected = [round(row[column], 2) for column in ("lift_pct", "lift_ci_low_pct", "lift_ci_high_pct")]
            assert [number(value) for value in re.findall(r"−?[\d.]+%", shown)] == expected

    weekly = output("experiment_weekly").query("period.str.startswith('week ')")
    assert chart(default, "weekly_lift")[0]["y"] == pytest.approx(weekly["lift_pct"].tolist())
    text = page_text(default)
    assert "**Week 8:** no lift can be detected. This does not prove that the lift is zero" in text
    assert "**Week 6:**" not in text  # its interval is above zero
    assert "Scenario, not a measured result" in text


def test_answers_tab_shows_all_12_answers():
    text = page_text(open_app(cities=[]))
    answers = output("answers")
    for q_id, rows in answers.groupby("q_id"):
        line = re.search(rf"\*\*{q_id}\. .+\*\*  \n(.+)", text).group(1)
        shown = [re.sub(r" (orders per user|orders|rows)$", "", part).split()[-1] for part in line.split(" · ")]
        assert [number(value) for value in shown] == pytest.approx(rows["value"].tolist(), abs=0.0051)
    assert "15 minutes at night and 10 minutes in the day" in text
