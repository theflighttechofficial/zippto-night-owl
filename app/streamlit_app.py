"""The dashboard page. This file formats and draws; all SQL is in queries.py.

Streamlit runs this file again from top to bottom after every click:
1. The sidebar gives the 4 filters.
2. queries.py runs with those filters and returns small tables.
3. The page draws them. No result is typed here: every number comes from the data or from outputs/*.csv.
"""

import logging
import math
from functools import partial

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import queries

REPO = "https://github.com/theflighttechofficial/zippto-night-owl"
COLOURS = {"Night": "#39408F", "Day": "#C77A0A", "Loss": "#B8432F"}
GREY = "#7A7F87"  # costs and targets, which are neither night, day nor a loss

# The filter choices. Left: value in the data. Right: label on the page.
OPTIONS = {
    "cities": {city: city for city in ("Bengaluru", "Gurugram", "Hyderabad", "Mumbai")},
    "bands": {"00-04": "00–04 (night)", "04-06": "04–06", "06-12": "06–12", "12-17": "12–17", "17-22": "17–22",
              "22-24": "22–24"},
    "groups": {"free_delivery": "Free delivery", "control": "Control"},
}

NO_ORDERS = "No orders match these filters."

# Text for the Answers tab. The answers themselves come from outputs/answers.csv.
QUESTIONS = {
    "Q1": ("Delivered orders after cleaning, all 16 weeks",
           "Delivered orders without duplicates and test orders. Refund rows and cancelled orders do not count."),
    "Q2": ("Net GMV by city since launch, highest first",
           "GMV minus refunds. A refund counts at the time of its original order."),
    "Q3": ("Share of orders since launch that are night orders",
           "Night orders divided by all delivered orders."),
    "Q4": ("Average order value since launch",
           "GMV divided by delivered orders, before discounts and refunds."),
    "Q5": ("On-time share since launch",
           "Orders delivered within the promised minutes, divided by all delivered orders."),
    "Q6": ("Contribution margin per order since launch",
           "Net revenue minus rider cost, packaging and night store cost. Refunds are not subtracted."),
    "Q7": ("City with the most negative contribution margin per night order",
           "The lowest contribution margin per night order since launch, after the city's own night store cost."),
    "Q8": ("Night repeat rate since launch",
           "Customers with 2 or more night orders, divided by customers with at least 1."),
    "Q9": ("Refund rate since launch",
           "Refunded GMV divided by GMV. A refund counts at the time of its original order."),
    "Q10": ("Duplicate order rows removed",
            "Raw rows after the first one for each order_id."),
    "Q11": ("Raw rows with timestamps in UTC",
            "Raw rows from legacy_pos, counted before duplicates and test orders are removed."),
    "Q12": ("Night orders per assigned user since launch, and the lift from free delivery",
            "Night orders divided by all assigned users of the group, including users without a night order."),
}


# ---------- numbers to text ----------

def indian(number, decimals=0):
    """Groups digits the Indian way: 265380 becomes 2,65,380."""
    whole, dot, fraction = f"{abs(number):.{decimals}f}".partition(".")
    groups = [whole[-3:]]
    whole = whole[:-3]
    while whole:
        groups.insert(0, whole[-2:])
        whole = whole[:-2]
    return ",".join(groups) + dot + fraction


def rupees(amount, decimals=2, crore=True):
    """₹9.70 crore, ₹475.08 or −₹21.52. The minus sign goes before the ₹."""
    if pd.isna(amount):
        return "n/a"
    sign = "−" if round(amount, decimals) < 0 else ""
    if crore and abs(amount) >= 1e7:
        return f"{sign}₹{abs(amount) / 1e7:.2f} crore"
    return f"{sign}₹{indian(amount, decimals)}"


def number(value, decimals=2):
    return "n/a" if pd.isna(value) else f"{value:.{decimals}f}".replace("-", "−")


def percent(value, decimals=2):
    return "n/a" if pd.isna(value) else number(value, decimals) + "%"


def p_value(p):
    return "< 0.0001" if p < 0.0001 else f"{p:.4f}"


def interval(middle, low, high, to_text=percent):
    return f"{to_text(middle)} ({to_text(low)} to {to_text(high)})"


def day(date, year=False):
    return f"{date.day} {date:%b %Y}" if year else f"{date.day} {date:%b}"


def makes_or_loses(margin):
    return f":red[**loses {rupees(abs(margin))}**]" if margin < 0 else f"**makes {rupees(margin)}**"


def loss_colour(value):
    """Styles a table cell: amounts below zero get the loss colour."""
    negative = value.startswith("−") if isinstance(value, str) else value < 0
    return f"color: {COLOURS['Loss']}" if negative else ""


# ---------- charts ----------

def show(fig, title, alt, key):
    """Draws one chart. The title is page text, so it wraps on a phone. Dragging is off, so a phone can scroll."""
    st.markdown(f"**{title}**")
    top = 36 if fig.layout.showlegend else 12
    fig.update_layout(height=330, margin={"l": 0, "r": 8, "t": top, "b": 0}, dragmode=False,
                      legend={"orientation": "h", "x": 0, "y": 1.02, "yanchor": "bottom"})
    fig.update_xaxes(fixedrange=True)
    fig.update_yaxes(fixedrange=True)
    st.plotly_chart(fig, width="stretch", key=key, alt=f"{title}. {alt}", config={"displayModeBar": False})


# Values stand outside the bars in one readable size. Without constraintext, Plotly shrinks them to the bar width.
BAR_LABELS = {"textposition": "outside", "constraintext": "none", "cliponaxis": False, "textfont": {"size": 12}}


def listing(labels, texts):
    """The values of a chart as one line of alt text."""
    return ", ".join(f"{label}: {text}" for label, text in zip(labels, texts)) + "."


def bars(labels, values, is_night, texts, unit):
    """Bar chart. A bar below zero gets the loss colour, the others the night or day colour."""
    kinds = ["Loss" if value < 0 else "Night" if night else "Day" for value, night in zip(values, is_night)]
    fig = go.Figure()
    for kind, colour in COLOURS.items():
        rows = [i for i, bar_kind in enumerate(kinds) if bar_kind == kind]
        if rows:  # one trace per colour, so the legend explains each colour
            fig.add_bar(name=kind, marker_color=colour, x=[labels[i] for i in rows], y=[values[i] for i in rows],
                        text=[texts[i] for i in rows], hovertemplate="%{x}: %{text}<extra></extra>", **BAR_LABELS)
    fig.update_layout(barmode="relative", bargap=0.5, barcornerradius=4, showlegend=True)
    fig.update_xaxes(categoryorder="array", categoryarray=labels)
    fig.update_yaxes(title=unit)
    return fig


def estimates(labels, values, lows, highs, texts, colours, unit):
    """Dots with their 95% confidence interval. The value is written under each label."""
    fig = go.Figure(go.Scatter(
        x=[f"{label}<br>{text}" for label, text in zip(labels, texts)], y=values, mode="markers",
        marker={"size": 10, "color": colours}, hoverinfo="skip",
        error_y={"type": "data", "symmetric": False, "array": [h - v for h, v in zip(highs, values)],
                 "arrayminus": [v - low for v, low in zip(values, lows)], "color": GREY, "thickness": 2, "width": 5}))
    fig.add_hline(y=0, line_color=GREY, line_width=1, layer="below")
    fig.update_xaxes(tickangle=0)
    fig.update_yaxes(title=unit)
    return fig


# ---------- filters ----------

def sidebar(weeks):
    """Draws the filters and returns the current choice as the parameters of the SQL queries."""
    numbers = weeks.index.tolist()
    launch_week = int(weeks.index[weeks["since_launch"]].min())
    defaults = {name: list(choices) for name, choices in OPTIONS.items()} | {"weeks": (launch_week, numbers[-1])}
    with st.sidebar:
        st.header("Filters")
        for name, title in (("cities", "City"), ("bands", "Hour band (IST)"), ("groups", "Experiment group")):
            st.pills(title, list(OPTIONS[name]), format_func=OPTIONS[name].get, selection_mode="multi",
                     default=defaults[name], key=name)
        st.select_slider("Weeks", numbers, value=defaults["weeks"], key="weeks",
                         format_func=lambda week: f"W{week}: {day(weeks.loc[week, 'first_day'])}")
        # A button's on_click runs before the page is drawn again, so the filters above show the new values.
        with st.container(horizontal=True):
            st.button(f"All {len(numbers)} weeks", on_click=st.session_state.update,
                      args=({"weeks": (numbers[0], numbers[-1])},))
            st.button("Reset filters", on_click=st.session_state.update, args=(defaults,))
    chosen = {name: [value for value in OPTIONS[name] if value in st.session_state[name]] for name in OPTIONS}
    first_week, last_week = st.session_state["weeks"]
    return chosen | {"first_week": first_week, "last_week": last_week}


def filter_line(filters, weeks):
    """The active filters in one line, because phones hide the sidebar."""
    parts = []
    for name, word in (("cities", "cities"), ("bands", "hour bands"), ("groups", "experiment groups")):
        chosen = [OPTIONS[name][value] for value in filters[name]]
        parts.append(f"all {word}" if len(chosen) == len(OPTIONS[name]) else ", ".join(chosen) or f"no {word}")
    first, last = filters["first_week"], filters["last_week"]
    dates = f"{day(weeks.loc[first, 'first_day'])} to {day(weeks.loc[last, 'last_day'], year=True)}"
    parts.append(f"weeks {first} to {last} ({dates})")
    return "**Filters:** " + " · ".join(parts)


# ---------- first screen ----------

def measures(facts):
    """Label, column, format and definition of the 6 measures. The KPI row, the table and Definitions use this list."""
    return [
        ("Orders", "orders", indian, "Delivered orders. Duplicates, test orders and cancelled orders are removed."),
        ("GMV", "gmv", rupees, "Value of the ordered goods, before discounts and refunds."),
        ("AOV", "aov", rupees, "Average order value: GMV divided by orders."),
        ("Margin per order", "margin_per_order", rupees,
         f"Contribution margin per order: {facts['goods_margin_pct']:.0f}% of (GMV minus discount), plus delivery fee, minus "
         f"rider cost for that hour, minus {rupees(facts['packaging_cost'], 0)} packaging, minus night store cost. Every night "
         f"store costs {rupees(facts['store_night_cost'], 0)} per night, shared equally by its orders of that night. "
         "Refunds are not subtracted."),
        ("Repeat rate", "repeat_pct", percent,
         "Customers with 2 or more orders in the selection, divided by customers with at least 1. "
         "The night repeat rate counts night orders only."),
        ("On time", "on_time_pct", percent,
         f"Orders delivered within the promised minutes. The promise is {facts['night_promise']:.0f} minutes at night and "
         f"{facts['day_promise']:.0f} minutes in the day."),
    ]


def first_screen(total, by_kind, facts):
    parts = []
    for is_night, name in ((True, "night"), (False, "day")):
        if is_night in by_kind.index:
            parts.append(f"a {name} order {makes_or_loses(by_kind.loc[is_night, 'margin_per_order'])}")
        else:
            parts.append(f"there are no {name} orders")
    sentence = " and ".join(parts)
    st.markdown(f"### {sentence[0].upper()}{sentence[1:]}.")

    kpis = total.to_dict() | {"repeat_pct": by_kind["repeat_pct"].get(True)}
    with st.container(horizontal=True, gap="xsmall"):  # 6 in a row on a laptop, 2 in a row on a phone
        for label, column, to_text, meaning in measures(facts):
            st.metric("Night repeat rate" if column == "repeat_pct" else label, to_text(kpis[column]), help=meaning, width=126)

    table = pd.DataFrame({
        name: {label: to_text(by_kind.loc[is_night, column]) if is_night in by_kind.index else "n/a"
               for label, column, to_text, _ in measures(facts)}
        for is_night, name in ((True, "Night orders"), (False, "Day orders"))})
    st.table(table.style.map(loss_colour), border="horizontal")


# ---------- the 5 tabs ----------

def overview(filters):
    bands = queries.by_hour_band(filters)
    if bands["orders"].sum() == 0:
        st.info(NO_ORDERS)
        return
    labels = [OPTIONS["bands"][band].replace(" (", "<br>(") for band in bands["hour_band"]]
    left, right = st.columns(2)
    with left:
        texts = [indian(n) for n in bands["orders"]]
        show(bars(labels, bands["orders"].tolist(), bands["is_night"], texts, "Orders"),
             "Orders by hour band (IST)", listing(bands["hour_band"], texts), "orders_by_band")
    with right:
        texts = [rupees(margin) for margin in bands["margin_per_order"]]
        show(bars(labels, bands["margin_per_order"].fillna(0).tolist(), bands["is_night"], texts, "₹ per order"),
             "Contribution margin per order by hour band (IST)", listing(bands["hour_band"], texts), "margin_by_band")

    weekly = queries.by_week(filters)
    lowest = weekly["margin_per_order"].min()
    fig, alt = go.Figure(), []
    if lowest < 0:
        fig.add_hrect(y0=1.3 * lowest, y1=0, fillcolor=COLOURS["Loss"], opacity=0.1, line_width=0, layer="below")
    for is_night, name in ((True, "Night"), (False, "Day")):
        rows = weekly[weekly["is_night"] == is_night]
        if len(rows):
            week_numbers, margins = rows["week_no"].tolist(), rows["margin_per_order"].tolist()
            texts = [f"W{week} {name.lower()} {rupees(margin)}" for week, margin in zip(week_numbers, margins)]
            fig.add_scatter(name=name, x=week_numbers, y=margins, line={"color": COLOURS[name], "width": 2}, marker={"size": 8},
                            mode="lines+markers+text", text=[""] * (len(rows) - 1) + [rupees(margins[-1])],  # label the last week
                            textposition="top center", cliponaxis=False, hovertext=texts, hoverinfo="text")
            alt += texts
    fig.add_hline(y=0, line_color=GREY, line_width=1, layer="below")
    fig.update_layout(showlegend=True)
    shown = sorted(weekly["week_no"].unique().tolist())
    start = day(queries.weeks().loc[shown[0], "first_day"])
    fig.update_xaxes(title=f"Week (W{shown[0]} starts on {start})", tickvals=shown, ticktext=[f"W{week}" for week in shown])
    fig.update_yaxes(title="₹ per order")
    show(fig, "Contribution margin per order by week, night and day", ", ".join(alt) + ".", "margin_by_week")
    if lowest < 0:
        st.caption("In the red area, orders lose money.")


def unit_economics(filters):
    steps = queries.margin_steps(filters)
    if steps.empty:
        st.info(NO_ORDERS)
    else:
        waterfalls(steps)
    left, right = st.columns(2)
    with left:
        city_margins(filters)
    with right:
        break_even(filters)


def waterfalls(steps):
    names = ["Goods margin<br>after discount", "Delivery fee", "Rider cost", "Packaging", "Night store cost",
             "Contribution<br>margin"]
    values = {is_night: [row["goods_margin"], row["delivery_fee"], -row["rider_cost"], -row["packaging_cost"],
                         -row["store_cost"], row["contribution_margin"]]
              for is_night, row in steps.iterrows()}
    # Both charts get the same scale, so a night bar and a day bar can be compared by length.
    highest = max(v[0] + v[1] for v in values.values())
    lowest = min(0, *(v[-1] for v in values.values()))
    room = 0.25 * (highest - lowest)
    for column, is_night, name in zip(st.columns(2), (True, False), ("Night", "Day")):
        with column:
            if is_night not in values:
                st.info(f"There are no {name.lower()} orders in this selection.")
                continue
            result = values[is_night][-1]
            texts = [rupees(value) for value in values[is_night]]
            fig = go.Figure(go.Waterfall(
                orientation="h", y=names, x=values[is_night], measure=["relative"] * 5 + ["total"], text=texts,
                increasing={"marker": {"color": COLOURS[name]}}, decreasing={"marker": {"color": GREY}},
                totals={"marker": {"color": COLOURS["Loss" if result < 0 else name]}},
                connector={"line": {"color": GREY, "width": 1}}, hoverinfo="skip", **BAR_LABELS))
            fig.update_layout(waterfallgap=0.35)
            fig.update_yaxes(autorange="reversed")
            fig.update_xaxes(title="₹ per order", range=[lowest - room, highest + room])
            show(fig, f"What one {name.lower()} order earns and costs", listing(names, texts).replace("<br>", " "),
                 f"waterfall_{name.lower()}")


def city_margins(filters):
    cities = queries.night_margin_by_city(filters)
    if cities.empty:
        st.info("There are no night orders in this selection.")
        return
    margins = cities["margin_per_order"].tolist()
    texts = [rupees(margin) for margin in margins]
    show(bars(cities["city"].tolist(), margins, [True] * len(cities), texts, "₹ per night order"),
         "Contribution margin per night order by city", listing(cities["city"], texts), "margin_by_city")


def break_even(filters):
    cities = queries.breakeven(filters)
    if cities.empty:
        st.info("The break-even chart needs at least one city and one week after the launch of night delivery.")
        return
    enough = int((cities["actual"] >= cities["breakeven"]).sum())
    fig, alt = go.Figure(), []
    for name, column, colour in (("Actual", "actual", COLOURS["Night"]), ("Break-even", "breakeven", GREY)):
        texts = [number(orders, 1) for orders in cities[column]]
        fig.add_bar(name=name, x=cities["city"].tolist(), y=cities[column].tolist(), marker_color=colour, text=texts,
                    hovertemplate="%{x}: %{text}<extra>" + name + "</extra>", **BAR_LABELS)
        alt.append(f"{name}: {listing(cities['city'], texts)}")
    fig.update_layout(bargap=0.3, bargroupgap=0.08, barcornerradius=4, showlegend=True)
    fig.update_yaxes(title="Orders per store-night")
    show(fig, f"Night orders per store-night: {enough} of {len(cities)} cities reach break-even", " ".join(alt),
         "breakeven")
    st.caption("Break-even is the number of orders at which the margin before store cost pays for the night store. This chart "
               "follows the city and week filters only, because all orders of a store share its nightly cost. Weeks before "
               "launch are ignored.")


def experiment(_filters):
    st.info("This tab shows the full experiment: all cities, all assigned customers, all weeks since launch. "
            "The filters do not change it.")
    results = queries.output("experiment").set_index("metric")
    primary, needed = results.loc["night_orders_per_user"], results.loc["break_even_lift"]
    st.markdown(f"#### Lift in night orders per customer: {percent(primary['lift_pct'])} "
                f"(95% CI {percent(primary['lift_ci_low_pct'])} to {percent(primary['lift_ci_high_pct'])}). "
                f"Lift needed to pay for free delivery: {percent(needed['lift_pct'])}.")

    table = {}
    for _, row in results[results["role"].isin(["primary", "secondary"])].iterrows():
        name, is_primary = row["label"], row["role"] == "primary"
        to_text = rupees if "(INR)" in name else percent if name.startswith("%") else partial(number, decimals=4)
        if pd.notna(row["lift_pct"]):
            effect = interval(row["lift_pct"], row["lift_ci_low_pct"], row["lift_ci_high_pct"])
        else:  # the weekly change has no lift, only a difference
            effect = "difference " + interval(row["difference"], row["diff_ci_low"], row["diff_ci_high"], to_text)
        name = name[0].upper() + name[1:].replace(" (INR)", "") + (" (primary)" if is_primary else "")
        table[name] = {"Free delivery": to_text(row["treatment"]), "Control": to_text(row["control"]), "Lift (95% CI)": effect,
                       "Holm p-value": p_value(row["p_value"] if is_primary else row["holm_p_value"])}
    st.table(pd.DataFrame(table).T, border="horizontal")
    st.caption("The margins here are before the night store cost. The Holm p-value corrects for testing several metrics. "
               "The primary metric keeps its own p-value. More detail: "
               f"[full readout]({REPO}/blob/main/report/experiment_readout.md).")

    weekly = queries.output("experiment_weekly")
    weekly = weekly[weekly["period"].str.startswith("week ")]
    fig = estimates([period.removeprefix("week ") for period in weekly["period"]], weekly["lift_pct"].tolist(),
                    weekly["lift_ci_low_pct"], weekly["lift_ci_high_pct"], [number(lift) for lift in weekly["lift_pct"]],
                    COLOURS["Night"], "Lift in night orders (%)")
    fig.add_hline(y=needed["lift_pct"], line_dash="dash", line_color=GREY,
                  annotation_text=f"Lift needed to break even: {percent(needed['lift_pct'])}", annotation_position="top left")
    fig.update_xaxes(title="Week since launch, with its lift in %")
    show(fig, "Weekly lift in night orders per customer, with 95% CI",
         listing(weekly["period"], [percent(lift) for lift in weekly["lift_pct"]]), "weekly_lift")
    for _, row in weekly[(weekly["lift_ci_low_pct"] <= 0) & (weekly["lift_ci_high_pct"] >= 0)].iterrows():
        st.markdown(f"- **{row['period'].capitalize()}:** no lift can be detected. This does not prove that the lift is zero: "
                    f"anything from {percent(row['lift_ci_low_pct'])} to {percent(row['lift_ci_high_pct'])} fits the data.")

    st.markdown("#### What if every customer paid the night fee?")
    scenario = queries.output("fee_scenario_by_city")
    period = st.radio("Weeks since launch", scenario["period"].unique(), horizontal=True, key="scenario_period")
    rows = scenario[scenario["period"] == period]
    profit, low, high = rows["profit_per_store_night"], rows["profit_ci_low"], rows["profit_ci_high"]
    texts = [rupees(p, 0) for p in profit]
    colours = [GREY if lo < 0 < hi else COLOURS["Loss" if p < 0 else "Night"] for p, lo, hi in zip(profit, low, high)]
    show(estimates(rows["city"].tolist(), profit.tolist(), low, high, texts, colours, "₹ per store-night"),
         f"{rows['label'].iloc[0].capitalize()}: profit per store-night by city, with 95% CI",
         listing(rows["city"], texts), "fee_scenario")
    st.caption("This assumes that all customers of a city would order like its control customers, who paid the fee. Profit is "
               "after the night store cost. A grey dot means too close to call: the 95% CI includes zero.")


def drill_down(filters):
    if queries.totals(filters)["orders"] == 0:
        st.info(NO_ORDERS)
        return
    city = st.selectbox("City", filters["cities"], key="city")
    total = queries.totals({**filters, "cities": [city]})
    stores = queries.stores(filters, city)
    if stores.empty:
        st.info(f"There are no orders in {city} for these filters.")
        return
    st.markdown(f"**Stores in {city}**")
    # The cells stay numbers, so a click on a column header sorts correctly. Only the display is formatted.
    st.dataframe(stores.style.format({"orders": indian, "night_orders": indian, "gmv": rupees, "aov": rupees, "margin": rupees,
                                      "margin_per_order": rupees, "on_time_pct": percent})
                 .map(loss_colour, subset=["margin", "margin_per_order"]),
                 hide_index=True, key="stores", alt=f"Stores in {city}",
                 column_order=["store_id", "orders", "night_orders", "gmv", "aov", "margin", "margin_per_order", "on_time_pct"],
                 column_config={"store_id": "Store", "orders": "Orders", "night_orders": "Night orders", "gmv": "GMV",
                                "aov": "AOV", "margin": "Total margin", "margin_per_order": "Margin per order",
                                "on_time_pct": "On time"})
    st.caption(f"All stores in {city}: {indian(total['orders'])} orders, GMV {rupees(total['gmv'])}, total contribution margin "
               f"{rupees(total['margin'])}.")

    store = st.selectbox("Store", stores["store_id"], key="store")
    count = int(stores.set_index("store_id").loc[store, "orders"])
    page = st.pagination(math.ceil(count / queries.PAGE_SIZE), max_visible_pages=5, key=f"page_{store}")
    orders = queries.orders_page(filters, store, page)
    orders["experiment_group"] = orders["experiment_group"].map(OPTIONS["groups"])
    st.markdown(f"**Orders of {store}**")
    steps = {"gmv": "GMV", "discount": "Discount", "goods_margin": "Goods margin", "delivery_fee": "Delivery fee",
             "net_revenue": "Net revenue", "rider_cost": "Rider cost", "packaging_cost": "Packaging",
             "margin_before_store": "Margin before store cost", "store_cost_alloc": "Night store cost",
             "contribution_margin": "Contribution margin"}
    time_column = st.column_config.DatetimeColumn("Time (IST)", format="D MMM YYYY, HH:mm")
    st.dataframe(orders.style.format(rupees, subset=list(steps))
                 .map(loss_colour, subset=["margin_before_store", "contribution_margin"]),
                 hide_index=True, key="orders", alt=f"Orders of {store}",
                 column_config=steps | {"order_id": "Order", "ts_ist": time_column, "kind": "Night or day",
                                        "experiment_group": "Group", "on_time": "On time"})
    first = (page - 1) * queries.PAGE_SIZE + 1
    st.caption(f"Orders {indian(first)} to {indian(first + len(orders) - 1)} of {indian(count)}, oldest first.")
    # The file is built by orders_csv only when somebody clicks, not on every page run.
    st.download_button(f"Download all {indian(count)} orders of {store} (CSV)",
                       data=partial(queries.orders_csv, filters, store), file_name=f"{store}_orders.csv", mime="text/csv",
                       on_click="ignore")


def answers(_filters):
    facts = queries.facts()
    st.info("These are the answers for all cities and customers. The filters do not change them. The delivery promise is "
            f"{facts['night_promise']:.0f} minutes at night and {facts['day_promise']:.0f} minutes in the day, so the two "
            "on-time shares in Q5 are measured against different promises.")
    table = queries.output("answers")
    for q_id, (question, definition) in QUESTIONS.items():
        rows = table[table["q_id"] == q_id]
        texts = []
        for part, value, unit in zip(rows["part"], rows["value"], rows["unit"]):
            text = {"INR": rupees(value, crore=False), "%": percent(value), "orders per user": f"{value:.4f} orders per user"
                    }.get(unit, f"{indian(value)} {unit}")
            texts.append(text if part == "all" else f"{part.replace('_', ' ').capitalize()} {text}")
        sql_file = rows["sql_file"].iloc[0]
        st.markdown(f"**{q_id}. {question}**  \n{' · '.join(texts)}")
        st.caption(f"{definition} Query: [{sql_file}]({REPO}/blob/main/{sql_file})")


# ---------- the page ----------

st.set_page_config(page_title="Zippto Night Owl", page_icon="🦉", layout="wide")
all_weeks = queries.weeks()
cost_facts = queries.facts()
active = sidebar(all_weeks)

st.header("Zippto Night Owl")
st.markdown("Are late-night orders making or losing money?")
st.markdown(filter_line(active, all_weeks))
selection = queries.totals(active)
if selection["orders"] == 0:
    st.info(f"{NO_ORDERS} Pick at least one city, hour band and experiment group, or press Reset filters in the sidebar "
            "(» at the top left on a phone).")
else:
    first_screen(selection, queries.night_vs_day(active), cost_facts)

TABS = {"Overview": overview, "Unit economics": unit_economics, "Experiment": experiment, "Drill-down": drill_down,
        "Answers": answers}
for tab, draw in zip(st.tabs(list(TABS)), TABS.values()):
    with tab:
        try:
            draw(active)
        except Exception:  # one broken tab must not take the other tabs down
            logging.exception("The tab %s failed", draw.__name__)
            st.error("This tab could not be loaded. The other tabs still work.")

with st.expander("Definitions"):
    lines = [f"**{label}:** {definition}" for label, _, _, definition in measures(cost_facts)]
    st.markdown("\n".join(f"- {line}" for line in [
        "**Night:** order time from 00:00 to 03:59 IST. Everything else is day.",
        *lines,
        "**Store-night:** one night-enabled store on one night since launch, with or without orders.",
        "**Break-even:** the orders per store-night at which the margin before store cost pays for the night store.",
        "**Lift:** how much more the free-delivery group did than the control group, in %.",
        "**95% CI:** the range of values that fit the data. If it includes 0, no effect can be detected.",
        "**Holm p-value:** a p-value that is corrected for testing several metrics at once."]))
launch = all_weeks[all_weeks["since_launch"]]["first_day"].min()
st.caption(f"Data: {day(all_weeks['first_day'].min())} to {day(all_weeks['last_day'].max(), year=True)}, IST. "
           f"Night delivery started on {day(launch, year=True)}. Code, queries and decisions: [GitHub repo]({REPO})")
