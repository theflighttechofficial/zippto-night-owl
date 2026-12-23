"""Checks the report and the CFO memo. Run python -m pipeline.build first, then python -m pytest.

The main check: every number in report/report.md and report/cfo_memo.md must be a value from outputs/*.csv
(rounded as the page shows it), an input from data/raw/cost_sheet.json, one of the decision's named constants,
or a small whole number that counts things (4 cities, week 8). That includes the rounded numbers in Varun's decision.
Only his answers in M7 are left out of that check.
"""

import csv
import json
import re
from pathlib import Path

import pytest

from pipeline import decision

ROOT = Path(__file__).resolve().parent.parent
REPORT = (ROOT / "report" / "report.md").read_text(encoding="utf-8")
MEMO = (ROOT / "report" / "cfo_memo.md").read_text(encoding="utf-8")

# Varun's decision, as he wrote it.
DECISION = (
    "Bring back the ₹25 night fee in all four cities. Free delivery got us about 15% more night orders, but it needed "
    "66% just to pay for itself. Keep nights running in Bengaluru, which should make money once everyone pays, and in "
    "Mumbai, which is too close to call. Gurugram and Hyderabad don't get enough orders per store, so run two night "
    "stores in each instead of four for 8 weeks, and raise the fee there to about ₹40 if they still fall short. I'd "
    "also test free delivery on orders above ₹600 for a random half of customers in Bengaluru and Mumbai, since an "
    "order that size can cover its own delivery."
)


def read(name):
    with open(ROOT / "outputs" / f"{name}.csv", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def rupees(value):
    value = float(value)
    return f"{'−' if round(value, 2) < 0 else ''}₹{abs(value):,.2f}"


def allowed_numbers():
    """Every number the report may show, as text with 0 to 4 decimals."""
    values, words = set(), set()
    for path in (ROOT / "outputs").glob("*.csv"):
        with open(path, encoding="utf-8", newline="") as f:
            for row in csv.reader(f):
                for cell in row:
                    try:
                        values.add(abs(float(cell)))
                    except ValueError:  # numbers inside text, such as "add 5 h 30 min"
                        words.update(re.findall(r"\d+", cell))
    costs = json.loads((ROOT / "data" / "raw" / "cost_sheet.json").read_text(encoding="utf-8"))
    values.update(v for k, v in costs.items() if k != "notes")
    values.add(100 * costs["gross_margin_on_goods"])
    values.update([decision.OFFER_MIN_ORDER, decision.RAISED_FEE, *decision.TRIAL_FEES, decision.STORES_AFTER_CUT])
    values.update([95, 80, 2026])  # 95% CI, 80% power, the year
    values.update(range(17))       # counts of things: 4 cities, 8 weeks, week 16, question 12
    shown = {f"{v:,.{d}f}" for v in values for d in range(5)}
    return shown | words


def prose(text):
    """The text without code, links, Varun's answers in M7, dates and labels such as 00–04 or 50/50."""
    text = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
    text = re.sub(r"\n## M7\. AI judgment\n.*?\n(?=## )", "\n", text, flags=re.DOTALL)
    text = "\n".join(line for line in text.splitlines() if not line.startswith("!["))
    text = re.sub(r"`[^`]*`|\(https?://[^)]*\)|https?://\S+", "", text)
    return re.sub(r"\d+/\d+|\d\d–\d\d|\d+-\d+", "", text)


@pytest.mark.parametrize("name, text", [("report", REPORT), ("memo", MEMO)])
def test_every_number_comes_from_the_outputs(name, text):
    allowed = allowed_numbers()
    tokens = re.findall(r"(?<![\w.,/])[−₹]*(\d+(?:,\d{3})*(?:\.\d+)?)(?![\w/])", prose(text))
    assert tokens
    unknown = sorted({t for t in tokens if t not in allowed})
    assert not unknown, f"numbers in the {name} that are not in outputs/*.csv: {unknown}"


def test_memo_is_page_one_of_the_report():
    assert REPORT.startswith(MEMO.rstrip("\n") + "\n<!-- page break -->\n")


def test_memo_starts_with_the_decision_word_for_word():
    headings = re.findall(r"^## (.+)$", MEMO, flags=re.MULTILINE)
    assert headings == ["Who is right", "My decision", "Evidence", "Risks",
                        "What to measure next, and the number that would change the decision"]
    assert f"## My decision\n\n> {DECISION}\n" in MEMO
    assert "about 15%" in DECISION and "66%" in DECISION
    lift = next(r for r in read("experiment") if r["metric"] == "night_orders_per_user")
    needed = next(r for r in read("experiment") if r["metric"] == "break_even_lift")
    assert round(float(lift["lift_pct"])) == 15 and round(float(needed["lift_pct"])) == 66  # his rounding fits the data


def test_memo_has_three_pieces_of_evidence_and_the_risks():
    evidence = MEMO.split("## Evidence")[1].split("## Risks")[0]
    assert len(re.findall(r"^\d\. ", evidence, flags=re.MULTILINE)) == 3
    risks = MEMO.split("## Risks")[1].split("## What to measure next")[0]
    for words in ("fee scenario is not measured", "Mumbai is too close to call", "deliver slower or lose customers",
                  "offer is unproven and needs a new random split"):
        assert words in risks
    argument = MEMO.split("## Who is right")[1].split("## My decision")[0]
    assert "The CFO is right" in argument and "Growth's habit is not shown" in argument


def test_memo_numbers_match_the_outputs():
    support = {(r["item"], r["measure"], r["city"]): float(r["value"]) for r in read("decision_support")}
    scenario = {r["city"]: r for r in read("fee_scenario_by_city") if r["period"] == "weeks 1-8"}
    answers = {(r["q_id"], r["part"]): r["value"] for r in read("answers")}
    mumbai = scenario["Mumbai"]
    assert (f"{rupees(mumbai['profit_per_store_night'])} (95% CI {rupees(mumbai['profit_ci_low'])} to "
            f"{rupees(mumbai['profit_ci_high'])})") in MEMO
    assert f"loses {rupees(-float(answers['Q6', 'night']))}" in MEMO
    for city in decision.FEE_CITIES:
        for fee in (25, decision.RAISED_FEE):
            share = support["f", f"share of fee-paid night orders that can be lost with 2 stores at a fee of {fee}", city]
            assert f"{share:.2f}%" in MEMO
    for city in decision.OFFER_CITIES:
        assert f"{support['b', 'lift in qualifying orders needed to break even', city]:.2f}%" in MEMO
        assert rupees(support["c", "worst-case cost of an 8-week test, nobody orders more", city]) in MEMO


def test_each_section_starts_with_its_answer():
    for heading in ("M1. ", "M2. ", "M3. ", "M4. ", "M5. ", "Bonus 1:", "Limitations"):
        section = REPORT.split(f"\n## {heading}")[1]
        first = section.split("\n\n")[1]
        assert first.startswith("**Answer:"), first
    headings = re.findall(r"^## (M\d)\. ", REPORT, flags=re.MULTILINE)
    assert headings == ["M1", "M2", "M3", "M4", "M5", "M7"] and REPORT.startswith("# M6. CFO memo")


def test_report_has_every_answer_and_query():
    answers = [r["q_id"] for r in read("answers")]
    for q_id in dict.fromkeys(answers):
        assert f"\n| [{q_id}](https://github.com/theflighttechofficial/zippto-night-owl/blob/main/sql/30_q{int(q_id[1:]):02d}.sql) | " in REPORT
        assert f"### {q_id}: `sql/30_q{int(q_id[1:]):02d}.sql`" in REPORT
    for figure in re.findall(r"!\[.*\]\((figures/.+\.svg)\)", REPORT):
        assert (ROOT / "report" / figure).exists()


def test_m7_has_varuns_four_answers():
    section = REPORT.split("\n## M7. AI judgment\n")[1].split("\n## ")[0]
    for question in ("Where AI helped", "How I checked it", "One place where it was wrong", "Where I chose not to use it"):
        assert re.search(rf"\*\*{question}\.\*\* \S", section), question


def test_no_claim_of_byte_identical_builds():
    assert "byte" not in REPORT.lower()


def test_pdf_was_printed_with_working_links():
    pdf = (ROOT / "report" / "report.pdf").read_bytes()
    assert pdf.startswith(b"%PDF")
    assert len(re.findall(rb"/Type\s*/Page[^s]", pdf)) >= 8
    assert b"/URI (https://zippto-night-owl-ifwktrnom4tlhgswjddbso.streamlit.app/)" in pdf
    assert b"/blob/main/sql/30_q12.sql)" in pdf
