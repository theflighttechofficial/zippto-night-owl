"""Writes the report: report/cfo_memo.md, report/report.md, report/report.html and report/report.pdf.

1. write_report builds the report as Markdown. Every number is read from outputs/*.csv, and some whole
   sections are taken from report/experiment_readout.md, which is also built from those files.
   Page 1 is the CFO memo, which is also saved on its own as report/cfo_memo.md.
2. The charts are drawn as SVG files in report/figures/, with the colours of the dashboard.
3. to_html turns the Markdown into one HTML page, with the charts inside it and a print style sheet.
4. print_pdf prints that page to report/report.pdf with headless Edge or Chrome.

build.py calls write_report. Run python -m pipeline.report to also print the PDF.
"""

import csv
import html
import json
import re
import subprocess
import tempfile
from pathlib import Path

from pipeline import answers, decision
from pipeline.stats import lift_text, num, p_text, pct, per_customer, rupees

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs"
REPORT = ROOT / "report"
DASHBOARD = "https://zippto-night-owl-ifwktrnom4tlhgswjddbso.streamlit.app/"
REPO = "https://github.com/theflighttechofficial/zippto-night-owl"
COLOURS = {"Night": "#39408F", "Day": "#C77A0A", "Loss": "#B8432F"}  # the dashboard's colours
GREY, INK, MUTED, GRID = "#7A7F87", "#1F2328", "#5A6069", "#E3E5E8"
PAGE_BREAK = "<!-- page break -->"
COSTS = json.loads((ROOT / "data" / "raw" / "cost_sheet.json").read_text(encoding="utf-8"))  # inputs, not results

# Varun's decision, word for word. Nothing in the code changes it.
DECISION = (
    "Bring back the ₹25 night fee in all four cities. Free delivery got us about 15% more night orders, but it needed "
    "66% just to pay for itself. Keep nights running in Bengaluru, which should make money once everyone pays, and in "
    "Mumbai, which is too close to call. Gurugram and Hyderabad don't get enough orders per store, so run two night "
    "stores in each instead of four for 8 weeks, and raise the fee there to about ₹40 if they still fall short. I'd "
    "also test free delivery on orders above ₹600 for a random half of customers in Bengaluru and Mumbai, since an "
    "order that size can cover its own delivery."
)

# Answers for the AI judgment section, aligned with AI_LOG.md.
AI_JUDGMENT = {
    "Where AI helped": (
        "AI helped with the coding, SQL queries, charts, tests, structured prompts (setting the cleaning, "
        "margin and statistical steps), testing decision options, and drafting the wording of the CFO memo decision."
    ),
    "How I checked it": (
        "I reviewed the outputs and ran 141 automated tests that recount figures from the raw data, compare SQL "
        "answers against outputs/*.csv, check that no number in the report is typed by hand, and inspect the PDF pages."
    ),
    "One place where it was wrong": (
        "Claude Code typed 28.40% by hand in decision 45 instead of 28.36% (from outputs/decision_support.csv). "
        "Earlier Claude chats also miscounted refunds moving between night and day (1,473 vs 2,946 and 1,411 vs 1,357) "
        "and suggested calling the −₹7.47 total margin drop proven when its Holm p-value is 0.0814."
    ),
    "Where I chose not to use it": (
        "I made the initial data cleaning calls (decisions 1 to 3), proposed the minimum-order offer idea, chose the "
        "final CFO decision after reviewing the trade-offs, wrote my reflection for M7, and handled package installs, "
        "commits and the final submission."
    ),
}


# ---------- reading the saved results ----------

def read(name):
    with open(OUT / f"{name}.csv", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def by(rows, *keys):
    """Rows as a dict, keyed by one column or a tuple of columns."""
    return {(r[keys[0]] if len(keys) == 1 else tuple(r[k] for k in keys)): r for r in rows}


def count(text):
    return num(text, 0)


def whole_rupees(value):
    """Fees, costs and thresholds that are whole rupees: ₹25, ₹2,300, as the dashboard writes them."""
    return f"{'−' if float(value) < 0 else ''}₹{abs(float(value)):,.0f}"


def table(header, rows):
    return "\n".join(["| " + " | ".join(header) + " |", "|" + "---|" * len(header),
                      *("| " + " | ".join(str(c) for c in row) + " |" for row in rows)])


def readout_sections():
    """The sections of report/experiment_readout.md by heading, one level lower for the report."""
    text = (REPORT / "experiment_readout.md").read_text(encoding="utf-8")
    sections = {}
    for part in text.split("\n## ")[1:]:
        heading, _, body = part.partition("\n")
        sections[heading.strip()] = body.strip().replace("\n### ", "\n#### ")
    return sections


# ---------- charts (SVG) ----------

def svg(width, height, body, title):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" '
            f'font-family="Segoe UI, Arial, sans-serif" font-size="13" fill="{INK}">'
            f"<title>{html.escape(title)}</title>{body}</svg>")


def text(x, y, value, anchor="middle", size=13, colour=INK, weight="normal"):
    return (f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" font-size="{size}" fill="{colour}" '
            f'font-weight="{weight}">{html.escape(value)}</text>')


def bar(x, base, end, width, colour, vertical=True, radius=3):
    """A bar from the baseline to its data end. Only the data end is rounded."""
    low, high = sorted((base, end))
    r = min(radius, (high - low) / 2, width / 2)
    if vertical:  # x is the left edge, base and end are y values
        if end < base:  # grows up: round the top
            d = (f"M{x},{high} V{low + r} Q{x},{low} {x + r},{low} H{x + width - r} "
                 f"Q{x + width},{low} {x + width},{low + r} V{high} Z")
        else:
            d = (f"M{x},{low} V{high - r} Q{x},{high} {x + r},{high} H{x + width - r} "
                 f"Q{x + width},{high} {x + width},{high - r} V{low} Z")
    else:  # x is the top edge, base and end are x values
        y, h = x, width
        if end > base:  # grows right: round the right end
            d = f"M{low},{y} H{high - r} Q{high},{y} {high},{y + r} V{y + h - r} Q{high},{y + h} {high - r},{y + h} H{low} Z"
        else:
            d = f"M{high},{y} H{low + r} Q{low},{y} {low},{y + r} V{y + h - r} Q{low},{y + h} {low + r},{y + h} H{high} Z"
    return f'<path d="{d}" fill="{colour}"/>'


def legend(items, x, y):
    parts = []
    for name, colour in items:
        parts.append(f'<rect x="{x}" y="{y - 10}" width="12" height="12" rx="2" fill="{colour}"/>')
        parts.append(text(x + 17, y, name, "start", 12, MUTED))
        x += 30 + 7.5 * len(name)
    return "".join(parts)


def columns(labels, values, kinds, labels_text, unit, title, height=270):
    """Columns from a zero line, coloured Night, Day or Loss, with the value at the end of each column."""
    width, left, right, top, bottom = 640, 64, 12, 34, 44
    present = [v for v in values if v is not None]
    low, high = min(0, *present), max(0, *present)
    pad = 0.18 * (high - low)
    low, high = low - (pad if low < 0 else 0), high + pad
    y = lambda v: top + (high - v) / (high - low) * (height - top - bottom)
    slot = (width - left - right) / len(labels)
    w = min(28, slot * 0.5)
    body = [f'<line x1="{left}" x2="{width - right}" y1="{y(0):.1f}" y2="{y(0):.1f}" stroke="{GREY}" stroke-width="1"/>',
            text(14, top - 14, unit, "start", 12, MUTED)]
    for i, (label, value, kind, shown) in enumerate(zip(labels, values, kinds, labels_text)):
        cx = left + slot * (i + 0.5)
        if value is not None:
            body.append(bar(cx - w / 2, y(0), y(value), w, COLOURS[kind]))
            body.append(text(cx, y(value) + (16 if value < 0 else -6), shown, size=12))
        else:
            body.append(text(cx, y(0) - 6, shown, size=12, colour=MUTED))
        for j, line in enumerate(label.split("\n")):
            body.append(text(cx, height - bottom + 18 + 14 * j, line, size=12, colour=MUTED))
    used = [k for k in COLOURS if k in kinds]
    body.append(legend([(k, COLOURS[k]) for k in used], width - right - 80 * len(used), 18))
    return svg(width, height, "".join(body), title)


def waterfalls(steps, panels, title):
    """Two horizontal waterfalls side by side on one scale: what one order earns and costs."""
    width, height, label_w, gap, top, row = 640, 232, 172, 20, 30, 28
    panel_w = (width - label_w - gap) / 2
    sums = [[sum(v[:i + 1]) for i in range(len(v) - 1)] + [v[-1]] for _, v, _ in panels]
    low = min(0, *(s for p in sums for s in p))
    high = max(s for p in sums for s in p)
    pad = 0.42 * (high - low)
    low, high = low - (0.05 * (high - low) if low < 0 else 0), high + pad
    body = []
    for i, step in enumerate(steps):
        body.append(text(label_w - 8, top + row * i + 19, step, "end", 12, MUTED))
    for p, (name, values, texts) in enumerate(panels):
        x0 = label_w + p * (panel_w + gap)
        x = lambda v: x0 + (v - low) / (high - low) * panel_w
        body.append(text(x0 + panel_w / 2, 16, f"{name} order", size=13, weight="600"))
        body.append(f'<line x1="{x(0):.1f}" x2="{x(0):.1f}" y1="{top - 4}" y2="{top + row * len(steps)}" stroke="{GREY}"/>')
        running = 0
        for i, (value, shown) in enumerate(zip(values, texts)):
            last = i == len(values) - 1
            start, end = (0, value) if last else (running, running + value)
            colour = COLOURS["Loss"] if last and value < 0 else COLOURS[name] if (last or value > 0) else GREY
            body.append(bar(top + row * i + 7, x(start), x(end), 16, colour, vertical=False))
            body.append(text(x(max(start, end, 0)) + 5, top + row * i + 19, shown, "start", 12))
            running = end
    body.append(text(label_w, height - 6, "₹ per order. Grey bars are costs.", "start", 12, MUTED))
    return svg(width, height, "".join(body), title)


def dots(labels, values, lows, highs, texts, reference, reference_text, unit, title, height=280):
    """One dot per period with its 95% confidence interval, and a dashed reference line."""
    width, left, right, top, bottom = 640, 64, 12, 30, 40
    low = min(0, *lows)
    high = max(*highs, reference)
    pad = 0.08 * (high - low)
    low, high = low - pad, high + pad
    y = lambda v: top + (high - v) / (high - low) * (height - top - bottom)
    slot = (width - left - right) / len(labels)
    body = [text(14, top - 12, unit, "start", 12, MUTED)]
    for tick in range(int(low // 20 * 20), int(high) + 1, 20):
        if low <= tick <= high:
            body.append(f'<line x1="{left}" x2="{width - right}" y1="{y(tick):.1f}" y2="{y(tick):.1f}" '
                        f'stroke="{GREY if tick == 0 else GRID}" stroke-width="1"/>')
            body.append(text(left - 6, y(tick) + 4, num(tick, 0), "end", 12, MUTED))
    body.append(f'<line x1="{left}" x2="{width - right}" y1="{y(reference):.1f}" y2="{y(reference):.1f}" '
                f'stroke="{MUTED}" stroke-width="1.5" stroke-dasharray="6 4"/>')
    body.append(text(width - right, y(reference) - 6, reference_text, "end", 12, MUTED))
    for i, (label, value, lo, hi, shown) in enumerate(zip(labels, values, lows, highs, texts)):
        cx = left + slot * (i + 0.5)
        body.append(f'<line x1="{cx:.1f}" x2="{cx:.1f}" y1="{y(hi):.1f}" y2="{y(lo):.1f}" stroke="{COLOURS["Night"]}" '
                    'stroke-width="2" stroke-linecap="round"/>')
        body.append(f'<circle cx="{cx:.1f}" cy="{y(value):.1f}" r="5" fill="{COLOURS["Night"]}" stroke="#fff" stroke-width="2"/>')
        body.append(text(cx, height - bottom + 18, label, size=12, colour=MUTED))
        body.append(text(cx, height - bottom + 33, shown, size=12))
    return svg(width, height, "".join(body), title)


def save_figure(name, content):
    folder = REPORT / "figures"
    folder.mkdir(exist_ok=True)
    (folder / f"{name}.svg").write_text(content, encoding="utf-8", newline="\n")
    return f"figures/{name}.svg"


# ---------- the CFO memo ----------

def memo():
    answer = by(read("answers"), "q_id", "part")
    effects = by(read("experiment"), "metric")
    weekly = by(read("experiment_weekly"), "period")
    scenario = by([r for r in read("fee_scenario_by_city") if r["period"] == "weeks 1-8"], "city")
    support = by(read("decision_support"), "item", "measure", "city")
    waterfall = by(read("margin_waterfall"), "step")
    total = by(read("breakeven_by_city"), "city")["All cities"]
    by_city = read("experiment_by_city")
    primary, needed = effects["night_orders_per_user"], effects["break_even_lift"]
    fee = support["inputs", "night fee paid by the control group", "All cities"]["value"]
    stores = decision.STORES_AFTER_CUT
    best = max(by_city, key=lambda r: float(r["lift_ci_high_pct"]))       # the city with the highest upper limit
    least = min(by_city, key=lambda r: float(r["break_even_lift_pct"]))   # the city that needed the smallest lift
    margin_fell = all(float(r["night_margin_diff_ci_high"]) < 0 for r in by_city)
    last = f"week {max(int(p.split()[1]) for p in weekly if p.startswith('week '))}"

    def s(item, measure, city):
        return support[item, measure, city]["value"]

    def ci(r, value, low, high, to_text=rupees):
        return f"{to_text(r[value])} (95% CI {to_text(r[low])} to {to_text(r[high])})"

    def profit(city):
        return ci(scenario[city], "profit_per_store_night", "profit_ci_low", "profit_ci_high")

    def need(city):
        return num(scenario[city]["breakeven_orders_per_store_night"], 1)

    lose = f"share of fee-paid night orders that can be lost with {stores} stores at a fee of"
    lose_now = f"share of night orders that can be lost at a fee of {decision.TRIAL_FEES[0]}"
    offer = "lift in qualifying orders needed to break even"
    detect = "smallest lift the test can detect (80% power, 5% two-sided)"
    worst = "worst-case cost of an 8-week test, nobody orders more"
    return "\n".join([
        "# M6. CFO memo: should Zippto keep night delivery?",
        "",
        "From Varun, December 2026. Every number comes from the queries in the repo; the full report follows.",
        "",
        "## Who is right",
        "",
        f"**The CFO is right: night orders lose money today.** After the night store cost a night order loses "
        f"{rupees(-float(answer['Q6', 'night']['value']))}, while a day order makes {rupees(answer['Q6', 'day']['value'])}. "
        f"A night store needs {num(total['breakeven_orders_per_store_night'], 1)} orders per store-night to break even and "
        f"gets {num(total['actual_orders_per_store_night'], 1)}. **Growth's habit is not shown.** Free delivery raised night "
        f"orders per customer by {pct(weekly['week 1']['lift_pct'])} in week 1, but by {last} the lift was "
        f"{ci(weekly[last], 'lift_pct', 'lift_ci_low_pct', 'lift_ci_high_pct', pct)}: it faded.",
        "",
        "## My decision",
        "",
        f"> {DECISION}",
        "",
        "## Evidence",
        "",
        f"1. **The night store cost and too few orders make the loss.** A night order earns "
        f"{rupees(waterfall['margin_before_store']['night_per_order'])} before the store, but the store costs "
        f"{rupees(-float(waterfall['night_store_cost']['night_per_order']))} per night order, and no city reaches "
        f"break-even. If everyone paid {whole_rupees(fee)}, profit per store-night would be {profit('Bengaluru')} in "
        f"Bengaluru, {profit('Mumbai')} in Mumbai, {rupees(scenario['Gurugram']['profit_per_store_night'])} in Gurugram and "
        f"{rupees(scenario['Hyderabad']['profit_per_store_night'])} in Hyderabad.",
        f"2. **Free delivery did not pay in any city.** It raised night orders per customer by {lift_text(primary)}, but "
        f"needed {pct(needed['lift_pct'])}. City by city (exploratory), the highest upper limit, "
        f"{pct(best['lift_ci_high_pct'])} in {best['city']}, is far below the smallest need, "
        f"{pct(least['break_even_lift_pct'])} in {least['city']}"
        + (", and night margin per customer fell in all four cities." if margin_fell else "."),
        f"3. **Two stores help Gurugram and Hyderabad more than a big fee.** Paying customers would give them "
        f"{num(scenario['Gurugram']['orders_per_store_night'], 1)} and {num(scenario['Hyderabad']['orders_per_store_night'], 1)} "
        f"night orders per store-night, against {need('Gurugram')} and {need('Hyderabad')} needed. With {stores} stores they "
        f"still break even after losing {pct(s('f', f'{lose} {float(fee):.0f}', 'Gurugram'))} and "
        f"{pct(s('f', f'{lose} {float(fee):.0f}', 'Hyderabad'))} of those orders at {whole_rupees(fee)}, or "
        f"{pct(s('f', f'{lose} {decision.RAISED_FEE}', 'Gurugram'))} and "
        f"{pct(s('f', f'{lose} {decision.RAISED_FEE}', 'Hyderabad'))} at {whole_rupees(decision.RAISED_FEE)}. A "
        f"{whole_rupees(decision.TRIAL_FEES[0])} fee with four stores leaves room to lose only "
        f"{pct(s('e', lose_now, 'Gurugram'))} and {pct(s('e', lose_now, 'Hyderabad'))}.",
        "",
        "## Risks",
        "",
        "- **The fee scenario is not measured.** It assumes every customer would order like the control group, who paid "
        "the fee. Customers used to free delivery may order less.",
        f"- **Mumbai is too close to call:** {profit('Mumbai')} per store-night. It needs {need('Mumbai')} night orders per "
        f"store-night and would get {num(scenario['Mumbai']['orders_per_store_night'], 1)}.",
        "- **Two stores may deliver slower or lose customers.** Riders travel further, and the numbers above assume the "
        "orders of the closed stores move to the open ones.",
        f"- **The {whole_rupees(decision.OFFER_MIN_ORDER)} offer is unproven and needs a new random split.** Nothing in this "
        "data shows that it brings more large orders, and half the customers already had free delivery.",
        "",
        "## What to measure next, and the number that would change the decision",
        "",
        f"- **Gurugram and Hyderabad, {stores} stores:** fee-paid night orders every week. If they fall by more than "
        f"{pct(s('f', f'{lose} {float(fee):.0f}', 'Gurugram'))} and {pct(s('f', f'{lose} {float(fee):.0f}', 'Hyderabad'))}, "
        f"raise the fee to {whole_rupees(decision.RAISED_FEE)}. If they fall by more than "
        f"{pct(s('f', f'{lose} {decision.RAISED_FEE}', 'Gurugram'))} and "
        f"{pct(s('f', f'{lose} {decision.RAISED_FEE}', 'Hyderabad'))} even then, {stores} stores do not pay there either.",
        f"- **Bengaluru and Mumbai:** night orders per store-night every week once the fee is back. Below {need('Bengaluru')} "
        f"in Bengaluru and {need('Mumbai')} in Mumbai, nights there lose money.",
        f"- **{whole_rupees(decision.OFFER_MIN_ORDER)} offer:** it must raise qualifying orders by "
        f"{pct(s('b', offer, 'Bengaluru'))} in Bengaluru and {pct(s('b', offer, 'Mumbai'))} in Mumbai; a smaller lift "
        f"means it does not pay. The test can detect {pct(s('d', detect, 'Bengaluru'))} and {pct(s('d', detect, 'Mumbai'))}, "
        f"and costs at most {rupees(s('c', worst, 'Bengaluru'))} and {rupees(s('c', worst, 'Mumbai'))} over 8 weeks.",
    ])


# ---------- the report sections ----------

def data_quality():
    log = read("dq_log")
    checks = read("clean_checks")
    check = by(checks, "step", "check_name")
    counts = by(read("clean_counts"), "measure")
    utc = by(read("utc_impact"), "true_bucket", "bucket_without_fix")
    alternatives = by(read("answer_alternatives"), "alternative", "part")
    answer = by(read("answers"), "q_id", "part")
    refund_own = "refunds placed by their own time, instead of the time of the order"
    copies = check["12_dedupe", "copies agree on every column except the 3 raw text ones"]
    exact, differ = [r for r in log if r["step"] == "12_dedupe"]
    both = check["10_timestamps", "order_ids logged by both systems have one ts_ist"]
    clean = [c for c in checks if re.match(r"(1\d|2\d)_", c["step"])]
    return "\n".join([
        "## M1. Data quality",
        "",
        f"**Answer: the raw file has {count(log[0]['rows_before'])} rows; after cleaning, {count(log[-1]['rows_after'])} "
        f"delivered orders remain.** Every step is logged in `outputs/dq_log.csv`, and all {len(clean)} checks of the "
        "cleaning and margin steps found 0 problems.",
        "",
        table(["Step", "Issue", "Fix", "Rows before", "Affected", "Rows after"],
              [[r["step"], r["issue"], r["rule"], count(r["rows_before"]), count(r["rows_affected"]), count(r["rows_after"])]
               for r in log]),
        "",
        "### Proofs",
        "",
        f"- **Duplicates:** {count(exact['rows_affected'])} exact copies and {count(differ['rows_affected'])} copies that "
        f"differ only in raw text were removed. Across {count(copies['rows_checked'])} order_ids, the copies agree on "
        f"every other column ({copies['problems']} problems), so the copy kept changes no number.",
        f"- **Refund time:** each refund takes the time of its original order. With the refund's own time, "
        f"{count(counts['refunds of day orders that would move into night']['n'])} refunds of day orders would move into "
        f"night and {count(counts['refunds of night orders that would move into day']['n'])} refunds of night orders into "
        f"day, and the night refund rate would read {pct(alternatives[refund_own, 'night']['value'])} instead of "
        f"{pct(answer['Q9', 'night']['value'])}.",
        f"- **UTC:** {count(answer['Q11', 'all']['value'])} legacy_pos rows were in UTC. Without the fix, "
        f"{count(utc['night', 'day']['orders'])} night orders would count as day and {count(utc['day', 'night']['orders'])} "
        f"day orders as night. The {count(both['rows_checked'])} orders logged by both systems get one IST time "
        f"({both['problems']} problems).",
        "",
        "### What was checked and found clean",
        "",
        table(["Step", "Check", "Rows checked", "Problems"],
              [[c["step"], c["check_name"], count(c["rows_checked"]), count(c["problems"])] for c in clean]),
    ])


def unit_economics():
    waterfall = by(read("margin_waterfall"), "step")
    bands = read("margin_by_band")
    band_city = by(read("margin_by_band_city"), "hour_band", "city")
    breakeven = read("breakeven_by_city")
    sensitivity = [r for r in read("margin_sensitivity") if r["city"] == "All cities"]
    total = by(breakeven, "city")["All cities"]
    cities = [r["city"] for r in breakeven if r["city"] != "All cities"]

    names = ["Goods margin after discount", "Delivery fee", "Rider cost", "Packaging", "Night store cost",
             "Contribution margin"]
    steps = ["goods_margin", "delivery_fee", "rider_cost", "packaging_cost", "night_store_cost", "contribution_margin"]
    panels = []
    for name in ("Night", "Day"):
        values = [float(waterfall[s][f"{name.lower()}_per_order"]) for s in steps]
        panels.append((name, values, [rupees(v) for v in values]))
    falls = save_figure("waterfall", waterfalls(names, panels, "What one night order and one day order earn and cost"))

    labels = [b["hour_band"].replace("-", "–") + ("\n(night)" if b["hour_band"] == "00-04" else "") for b in bands]
    values = [float(b["contribution_margin_per_order"]) if b["contribution_margin_per_order"] else None for b in bands]
    kinds = ["Loss" if v is not None and v < 0 else "Night" if b["hour_band"] == "00-04" else "Day"
             for v, b in zip(values, bands)]
    texts = [rupees(b["contribution_margin_per_order"]) if b["contribution_margin_per_order"] else "no orders" for b in bands]
    band_chart = save_figure("margin_by_band", columns(labels, values, kinds, texts, "₹ per order",
                                                       "Contribution margin per order by hour band (IST)", height=215))
    city_values = [float(by(breakeven, "city")[c]["contribution_margin_per_order"]) for c in cities]
    city_chart = save_figure("margin_by_city", columns(cities, city_values, ["Loss" if v < 0 else "Night" for v in city_values],
                                                       [rupees(v) for v in city_values], "₹ per night order",
                                                       "Contribution margin per night order by city", height=185))
    return "\n".join([
        "## M2. Unit economics",
        "",
        f"**Answer: no, night orders are not margin-positive.** Since launch a night order loses "
        f"{rupees(waterfall['contribution_margin']['night_per_order'])} after the night store cost, while a day order makes "
        f"{rupees(waterfall['contribution_margin']['day_per_order'])}. Before the store cost a night order still makes "
        f"{rupees(waterfall['margin_before_store']['night_per_order'])}, but the night store costs "
        f"{rupees(-float(waterfall['night_store_cost']['night_per_order']))} per night order. Over the 8 weeks the "
        f"{count(total['night_orders'])} night orders lost {rupees(-float(total['contribution_margin_total']))} together.",
        "",
        f"Contribution margin = {num(100 * COSTS['gross_margin_on_goods'], 0)}% of (GMV minus discount) + delivery fee − "
        f"rider cost for the hour − {whole_rupees(COSTS['packaging_cost_per_order'])} packaging − the night order's share of its "
        f"store-night cost ({whole_rupees(COSTS['night_store_cost_per_store_per_night_inr'])} per store per night, spread over "
        "that night's orders).",
        "",
        f"![What one night order and one day order earn and cost, in ₹ per order]({falls})",
        "",
        table(["Step", "Night order", "Day order"],
              [[r["step"].replace("_", " "), rupees(r["night_per_order"]), rupees(r["day_per_order"])]
               for r in read("margin_waterfall")]),
        "",
        "### Are night orders margin-positive?",
        "",
        f"Before the night store cost, yes: {rupees(total['margin_before_store_per_order'])} per night order. After it, no: "
        f"{rupees(total['contribution_margin_per_order'])}. The same holds in every city.",
        "",
        table(["City", "Before store cost, per night order", "After store cost, per night order"],
              [[r["city"], rupees(r["margin_before_store_per_order"]), rupees(r["contribution_margin_per_order"])]
               for r in breakeven]),
        "",
        PAGE_BREAK,  # keeps the heading with its chart
        "### Margin by hour band and city",
        "",
        "The loss sits in the night band only: every day band makes money in every city.",
        "",
        f"![Contribution margin per order by hour band, all cities, since launch]({band_chart})",
        "",
        table(["Hour band", *cities],
              [[b["hour_band"].replace("-", "–"),
                *(rupees(band_city[b["hour_band"], c]["contribution_margin_per_order"]) or "no orders" for c in cities)]
               for b in bands]),
        "",
        f"![Contribution margin per night order by city, since launch]({city_chart})",
        "",
        "### Break-even",
        "",
        f"A night store breaks even at {num(total['breakeven_orders_per_store_night'], 1)} orders per store-night; it gets "
        f"{num(total['actual_orders_per_store_night'], 1)}. No city reaches its break-even.",
        "",
        table(["City", "Store-nights", "Night orders", "Margin before store per order", "Break-even orders per store-night",
               "Actual orders per store-night", "Gap"],
              [[r["city"], count(r["store_nights"]), count(r["night_orders"]), rupees(r["margin_before_store_per_order"]),
                num(r["breakeven_orders_per_store_night"], 1), num(r["actual_orders_per_store_night"], 1),
                num(r["gap_orders_per_store_night"], 1)] for r in breakeven]),
        "",
        "### Refund sensitivity",
        "",
        "Refunds are left out of the main margin, as question 6 defines it. Night loses money under all three ways of "
        "counting them.",
        "",
        table(["Refunds", "Night contribution margin per order", "Day contribution margin per order"],
              [[r["definition"], rupees(r["contribution_margin_per_order"]),
                rupees(next(d["contribution_margin_per_order"] for d in sensitivity
                            if d["definition_no"] == r["definition_no"] and d["bucket"] == "day"))]
               for r in sensitivity if r["bucket"] == "night"]),
    ])


def answer_section():
    rows = read("answers")
    text = (ROOT / "data" / "raw" / "questions.md").read_text(encoding="utf-8")
    questions = {f"Q{n}": q.strip() for n, q in re.findall(r"^(\d+)\. (.+)$", text, flags=re.MULTILINE)}
    alternatives = read("answer_alternatives")
    table_rows, notes = [], []
    for q_id, path in answers.question_files():
        sql = path.read_text(encoding="utf-8")
        definition = re.match(r"-- What: (.+)", sql).group(1)
        parts = [(r["part"], r["display_value"], r["unit"]) for r in rows if r["q_id"] == q_id]
        table_rows.append([f"[{q_id}]({REPO}/blob/main/sql/{path.name})", questions[q_id], answers.answer_text(parts), definition])
        if q_id in answers.NOTES:
            notes.append(f"- **{q_id}:** {answers.NOTES[q_id]}")
        for name in dict.fromkeys(a["alternative"] for a in alternatives if a["q_id"] == q_id):
            alt = [(a["part"], a["display_value"], a["unit"]) for a in alternatives
                   if a["q_id"] == q_id and a["alternative"] == name]
            notes.append(f"- **{q_id}, alternative, not the answer** ({name}): {answers.answer_text(alt).replace('<br>', ', ')}")
    return "\n".join([
        "## M3. The 12 answers",
        "",
        f"**Answer: there are {count(by(rows, 'q_id')['Q1']['value'])} delivered orders after cleaning, and a night order "
        f"since launch loses {rupees(-float(by(rows, 'q_id', 'part')['Q6', 'night']['value']))}.** Each answer comes from one "
        "query in `sql/`. Each question number links to its query on GitHub, and all 12 queries are printed in Appendix A.",
        "",
        table(["#", "Question", "Answer", "Definition used"], table_rows),
        "",
        "### Footnotes",
        "",
        *notes,
    ])


def experiment_section(sections):
    effects = by(read("experiment"), "metric")
    weekly = [r for r in read("experiment_weekly") if r["period"].startswith("week ")]
    needed = effects["break_even_lift"]
    city = read("experiment_by_city")
    lift_chart = save_figure("weekly_lift", dots(
        [r["period"].replace("week ", "Week ") for r in weekly], [float(r["lift_pct"]) for r in weekly],
        [float(r["lift_ci_low_pct"]) for r in weekly], [float(r["lift_ci_high_pct"]) for r in weekly],
        [pct(r["lift_pct"]) for r in weekly], float(needed["lift_pct"]),
        f"Lift needed to pay for free delivery: {pct(needed['lift_pct'])}", "Lift in night orders per customer (%)",
        "Weekly lift in night orders per customer, with 95% CI"))
    return "\n".join([
        "## M4. Experiment: free night delivery",
        "",
        f"**Answer: free delivery raised night orders per customer by {lift_text(effects['night_orders_per_user'])}, but it "
        f"needed {lift_text(needed)} to pay for itself, so it lost night margin.** The lift also got smaller: by week 8 no "
        "lift can be detected. The primary metric, night orders per assigned customer, was not fixed in advance: "
        "its result was already known when this readout was planned.",
        "",
        "### Was the test fair?", "", sections["Was the test fair?"], "",
        "### Results", "", sections["Results"], "",
        "### Does it pay?", "", sections["Does it pay?"], "",
        "### Did the effect last?", "",
        f"![Weekly lift in night orders per customer with 95% CI; the dashed line is the lift needed to break even]({lift_chart})",
        "", sections["Did the effect last?"], "",
        "### By city (exploratory)", "",
        "The experiment was not planned per city, so these intervals are a guide, not a proof. Profit is per store-night, "
        "after the night store cost.",
        "",
        table(["City", "Lift in night orders (95% CI)", "Lift needed", "Change in night margin per customer (95% CI)",
               "Profit today", "Profit if everyone pays (95% CI)"],
              [[r["city"], f"{pct(r['lift_pct'])}<br>({pct(r['lift_ci_low_pct'])} to {pct(r['lift_ci_high_pct'])})",
                pct(r["break_even_lift_pct"]),
                f"{rupees(r['night_margin_difference'])}<br>({rupees(r['night_margin_diff_ci_low'])} to "
                f"{rupees(r['night_margin_diff_ci_high'])})",
                rupees(r["profit_per_store_night_today"]),
                f"{rupees(r['profit_per_store_night_fee_scenario'])}<br>({rupees(r['fee_scenario_ci_low'])} to "
                f"{rupees(r['fee_scenario_ci_high'])})"] for r in city]),
        "",
        "### Scenario by city: everyone pays the night fee", "", sections["Scenario by city: everyone pays the night fee"], "",
        "### Several metrics were tested", "", sections["Several metrics were tested"], "",
        "### What is proven", "", sections["What is proven"], "",
        "### What is not proven", "", sections["What is not proven"], "",
        "### How this result could be wrong", "", sections["How this result could be wrong"],
    ])


def dashboard():
    return "\n".join([
        "## M5. Live dashboard",
        "",
        f"**Answer: the dashboard is live at [{DASHBOARD}]({DASHBOARD}) and reads the same cleaned data and the same "
        "outputs as this report.** Code, queries and decisions are at "
        f"[{REPO}]({REPO}). The sidebar filters by city, hour band, experiment group and weeks. The top of the page says "
        "whether a night order and a day order make or lose money, with the key figures for night and day.",
        "",
        "- **Overview:** orders and contribution margin per order by hour band, and margin per order by week for night "
        "and day.",
        "- **Unit economics:** the night and day waterfalls, margin per night order by city, and night orders per "
        "store-night against break-even.",
        "- **Experiment:** the results table with Holm p-values, the weekly lift against the lift needed, and the fee "
        "scenario by city. It always shows the full experiment; the filters do not change it.",
        "- **Drill-down:** every store of a city, then every order of a store with its margin steps, as a CSV download.",
        "- **Answers:** the 12 answers with their definitions and a link to each query.",
    ])


def ai_judgment():
    return "\n".join(["## M7. AI judgment", "", *(f"**{q}.** {a}\n" for q, a in AI_JUDGMENT.items())]).rstrip()


def bonus_and_limitations(sections):
    return "\n".join([
        "## Bonus 1: do night users order more in the day too?",
        "",
        "**Answer: no clear effect.**",
        "",
        sections["Bonus 1: do night users order more in the day too?"],
        "",
        "## Limitations",
        "",
        "**Answer: the margin leaves out some real costs, and 8 weeks is short.**",
        "",
        "- **Rider cost** is one fixed amount per order for each hour, not the real cost of each trip.",
        "- **Refunds** are left out of the main margin, as question 6 defines it; M2 shows the margin with them.",
        "- **The night store cost** is the only fixed cost in the data. Other costs of running nights are not in it.",
        "- **Only 8 weeks since launch.** The lift was still falling at the end, so the lasting effect is unknown.",
        "- **The city split and the fee scenario are not measured results.** The experiment was planned for all cities "
        "together, and nobody who had free delivery was moved back to paying.",
        "- **On-time shares** compare different promises: night orders are promised a longer time than day orders.",
    ])

def appendix():
    parts = ["## Appendix A: the 12 queries", ""]
    for q_id, path in answers.question_files():
        parts += [f"### {q_id}: `sql/{path.name}`", "", "```sql", path.read_text(encoding="utf-8").strip(), "```", ""]
    rows = read("decision_support")
    parts += [PAGE_BREAK, "## Appendix B: numbers behind the decision", "",
              "From `outputs/decision_support.csv` (`pipeline/decision.py`). Items: a goods value that earns the fee, "
              f"b to d the {whole_rupees(decision.OFFER_MIN_ORDER)} offer, e and f Gurugram and Hyderabad.", "",
              table(["Item", "Measure", "City", "Value"],
                    [[r["item"], r["measure"], r["city"],
                      rupees(r["value"]) if r["unit"] == "INR" else pct(r["value"]) if r["unit"] == "%"
                      else num(r["value"], 4 if r["unit"] == "orders per customer" else 2 if "per store-night" in r["measure"] else 0)]
                     for r in rows])]
    return "\n".join(parts)


def write_report():
    sections = readout_sections()
    memo_text = memo()
    body = [memo_text, PAGE_BREAK, "# Zippto Night Owl: are late-night orders making or losing money?", "",
            "Report for India AI Open, Round 2. Every number is read from `outputs/*.csv`, which `python -m pipeline.build` "
            "writes from the raw data. Each rebuild gives identical data: the same rows and values.", "",
            data_quality(), PAGE_BREAK, unit_economics(), PAGE_BREAK, answer_section(), PAGE_BREAK,
            experiment_section(sections), "", dashboard(), "", ai_judgment(), "", bonus_and_limitations(sections),
            PAGE_BREAK, appendix()]
    REPORT.mkdir(exist_ok=True)
    (REPORT / "cfo_memo.md").write_text(memo_text + "\n", encoding="utf-8", newline="\n")
    report = "\n".join(body) + "\n"
    (REPORT / "report.md").write_text(report, encoding="utf-8", newline="\n")
    (REPORT / "report.html").write_text(to_html(report), encoding="utf-8", newline="\n")


# ---------- Markdown to HTML (only what the report uses) ----------

CSS = """
@page { size: A4; margin: 14mm 15mm 16mm; @bottom-right { content: counter(page); font: 9pt 'Segoe UI', Arial; color: #5A6069; } }
body { font-family: 'Segoe UI', Arial, sans-serif; font-size: 11pt; line-height: 1.35; color: #1F2328; }
h1 { font-size: 17pt; margin: 0 0 6pt; } h2 { font-size: 14pt; margin: 14pt 0 6pt; break-after: avoid; }
h3 { font-size: 12pt; margin: 12pt 0 4pt; break-after: avoid; } h4 { font-size: 11pt; margin: 8pt 0 4pt; }
p, li { margin: 0 0 5pt; } ul, ol { margin: 0 0 6pt; padding-left: 18pt; }
table { border-collapse: collapse; width: 100%; margin: 4pt 0 8pt; font-size: 11pt; }
th, td { border-bottom: 1px solid #E3E5E8; padding: 3pt 5pt; text-align: left; vertical-align: top; }
th { border-bottom: 1.5px solid #7A7F87; } td.n, th.n { text-align: right; white-space: nowrap; } td.nw { white-space: nowrap; } table.keep { break-inside: avoid; }
tr { break-inside: avoid; } thead { display: table-header-group; }
pre { font-size: 9pt; background: #F6F7F8; padding: 6pt; white-space: pre-wrap; break-inside: avoid; }
code { font-family: Consolas, monospace; font-size: 0.92em; }
blockquote { margin: 4pt 0 8pt; padding: 6pt 10pt; border-left: 3pt solid #39408F; background: #F3F4FA; }
figure { margin: 6pt 0 10pt; break-inside: avoid; } figure svg { width: 100%; height: auto; }
figcaption { font-size: 11pt; color: #5A6069; } a { color: #39408F; }
.page-break { break-after: page; }
.memo, .memo table { font-size: 11pt; } .memo h1 { font-size: 16pt; } .memo h2 { font-size: 12.5pt; margin: 8pt 0 3pt; }
.memo p, .memo li { margin-bottom: 3pt; } .memo blockquote { font-size: 11pt; }
"""


def inline(text):
    text = html.escape(text, quote=False).replace("&lt;br&gt;", "<br>")
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    return re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', text)


def is_number(cell):
    return bool(re.fullmatch(r"[−₹\d.,% ()to]+|n/a|no orders", cell.strip())) and any(ch.isdigit() for ch in cell)


def to_html(markdown):
    out, lines, i = [], markdown.split("\n"), 0
    paragraph = []

    def flush():
        if paragraph:
            out.append(f"<p>{inline(' '.join(paragraph))}</p>")
            paragraph.clear()

    while i < len(lines):
        line = lines[i]
        if line.startswith("```"):
            flush()
            end = lines.index("```", i + 1)
            out.append(f"<pre><code>{html.escape(chr(10).join(lines[i + 1:end]))}</code></pre>")
            i = end + 1
            continue
        if line == PAGE_BREAK:
            flush()
            out.append('</div><div class="page-break"></div><div>')
        elif m := re.match(r"(#{1,4}) (.+)", line):
            flush()
            out.append(f"<h{len(m.group(1))}>{inline(m.group(2))}</h{len(m.group(1))}>")
        elif m := re.fullmatch(r"!\[(.+)\]\((.+)\)", line):
            flush()
            out.append(f"<figure>{(REPORT / m.group(2)).read_text(encoding='utf-8')}"
                       f"<figcaption>{inline(m.group(1))}</figcaption></figure>")
        elif line.startswith("|"):
            flush()
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split(" | ")])
                i += 1
            header, body = rows[0], rows[2:]
            numeric = [all(is_number(r[k]) for r in body if k < len(r)) for k in range(len(header))]
            def cell(tag, k, c):
                classes = " ".join(n for n, on in (("n", numeric[k]), ("nw", len(c) <= 12)) if on)
                return f'<{tag}{f" class={chr(34)}{classes}{chr(34)}" if classes else ""}>{inline(c)}</{tag}>'
            short = ' class="keep"' if len(body) <= 16 else ""
            out.append(f"<table{short}><thead><tr>" + "".join(cell("th", k, c) for k, c in enumerate(header)) + "</tr></thead><tbody>"
                       + "".join("<tr>" + "".join(cell("td", k, c) for k, c in enumerate(r)) + "</tr>" for r in body)
                       + "</tbody></table>")
            continue
        elif line.startswith(("- ", "1. ")) or re.match(r"\d+\. ", line):
            flush()
            tag = "ul" if line.startswith("- ") else "ol"
            items = []
            while i < len(lines) and (lines[i].startswith("- ") if tag == "ul" else re.match(r"\d+\. ", lines[i])):
                items.append(re.sub(r"^(- |\d+\. )", "", lines[i]))
                i += 1
            out.append(f"<{tag}>" + "".join(f"<li>{inline(t)}</li>" for t in items) + f"</{tag}>")
            continue
        elif line.startswith("> "):
            flush()
            out.append(f"<blockquote><p>{inline(line[2:])}</p></blockquote>")
        elif not line.strip():
            flush()
        else:
            paragraph.append(line)
        i += 1
    flush()
    page = "\n".join(out)
    first, _, rest = page.partition('</div><div class="page-break"></div><div>')
    return ("<!DOCTYPE html>\n<html lang=\"en\"><head><meta charset=\"utf-8\"><title>Zippto Night Owl report</title>"
            f"<style>{CSS}</style></head><body><div class=\"memo\">{first}</div><div class=\"page-break\"></div>"
            f"<div>{rest}</div></body></html>\n")


# ---------- PDF ----------

BROWSERS = [Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"),
            Path("C:/Program Files/Google/Chrome/Application/chrome.exe"),
            Path("/usr/bin/google-chrome"), Path("/usr/bin/chromium"), Path("/usr/bin/microsoft-edge")]


def print_pdf():
    browser = next((b for b in BROWSERS if b.exists()), None)
    if browser is None:
        raise SystemExit("No Edge or Chrome found to print report/report.pdf.")
    pdf = REPORT / "report.pdf"
    with tempfile.TemporaryDirectory() as profile:
        subprocess.run([str(browser), "--headless", "--disable-gpu", "--no-first-run", "--no-pdf-header-footer",
                        f"--user-data-dir={profile}", f"--print-to-pdf={pdf}", (REPORT / "report.html").as_uri()],
                       check=True, timeout=180, capture_output=True)
    print(f"wrote {pdf}")


if __name__ == "__main__":
    write_report()
    print("wrote report/cfo_memo.md, report/report.md and report/report.html")
    print_pdf()
