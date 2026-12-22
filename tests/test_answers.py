"""Checks the 12 answers. Run python -m pipeline.build first, then python -m pytest.

Every question file in sql/ is run again here, on the saved parquet files and the raw CSV files,
and must give the same values as outputs/answers.csv.
"""

import csv
import re
from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).resolve().parent.parent
QUESTIONS = [f"Q{n}" for n in range(1, 13)]


def read_output(name):
    with open(ROOT / "outputs" / name, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


ANSWERS = read_output("answers.csv")


def answer(q_id):
    """The values of one question, by part."""
    return {r["part"]: float(r["value"]) for r in ANSWERS if r["q_id"] == q_id}


@pytest.fixture(scope="module")
def con():
    """The same table names the build uses, but read from the saved files."""
    c = duckdb.connect()
    load = (ROOT / "sql" / "00_load.sql").read_text(encoding="utf-8")
    c.execute(load.replace("'data/raw/", f"'{(ROOT / 'data/raw').as_posix()}/"))
    for name in ("orders_delivered", "order_margin", "store_nights", "refunds"):
        path = (ROOT / "data" / "clean" / f"{name}.parquet").as_posix()
        c.execute(f"CREATE VIEW {name} AS SELECT * FROM read_parquet('{path}')")
    return c


def test_all_12_questions_are_present():
    assert list(dict.fromkeys(r["q_id"] for r in ANSWERS)) == QUESTIONS


@pytest.mark.parametrize("q_id", QUESTIONS)
def test_sql_file_gives_the_saved_answer(q_id, con):
    saved = [r for r in ANSWERS if r["q_id"] == q_id]
    assert len({r["sql_file"] for r in saved}) == 1
    rerun = con.execute((ROOT / saved[0]["sql_file"]).read_text(encoding="utf-8")).fetchall()
    assert [(part, unit) for part, _, unit in rerun] == [(r["part"], r["unit"]) for r in saved]
    assert [float(value) for _, value, _ in rerun] == pytest.approx([float(r["value"]) for r in saved], rel=1e-12)


def test_q2_cities_sum_to_the_overall_net_gmv(con):
    overall = con.execute("SELECT sum(gmv) - sum(refund_amt) FROM orders_delivered WHERE since_launch").fetchone()[0]
    assert len(answer("Q2")) == 4
    assert sum(answer("Q2").values()) == pytest.approx(float(overall), abs=0.01)


def test_q3_matches_its_counts(con):
    night = con.execute("SELECT count(*) FROM orders_delivered WHERE since_launch AND is_night").fetchone()[0]
    day = con.execute("SELECT count(*) FROM orders_delivered WHERE since_launch AND NOT is_night").fetchone()[0]
    assert answer("Q3")["night"] == pytest.approx(100 * night / (night + day))


def test_q6_equals_the_margin_waterfall():
    last = read_output("margin_waterfall.csv")[-1]
    assert last["step"] == "contribution_margin"
    assert answer("Q6")["night"] == pytest.approx(float(last["night_per_order"]), abs=0.00001)
    assert answer("Q6")["day"] == pytest.approx(float(last["day_per_order"]), abs=0.00001)


def test_q7_is_the_lowest_city_in_the_breakeven_table():
    cities = {r["city"]: float(r["contribution_margin_per_order"])
              for r in read_output("breakeven_by_city.csv") if r["city"] != "All cities"}
    lowest = min(cities, key=cities.get)
    assert answer("Q7") == {lowest: pytest.approx(cities[lowest], abs=0.00001)}


def test_q10_and_q11_equal_the_cleaning_log():
    log = read_output("dq_log.csv")
    assert answer("Q10")["all"] == sum(int(r["rows_affected"]) for r in log if r["step"] == "12_dedupe")
    assert answer("Q11")["all"] == sum(int(r["rows_affected"]) for r in log if r["step"] == "10_timestamps")


def test_q12_divides_by_every_assigned_user():
    # Counted in plain Python from the raw assignment file, with orders from the margin table's group column.
    with open(ROOT / "data" / "raw" / "experiment_assignment.csv", encoding="utf-8", newline="") as f:
        groups = [r["experiment_group"] for r in csv.DictReader(f)]
    path = (ROOT / "data" / "clean" / "order_margin.parquet").as_posix()
    orders = dict(duckdb.connect().execute(f"""
        SELECT experiment_group, count(*) FROM read_parquet('{path}') WHERE is_night AND since_launch GROUP BY 1""").fetchall())
    free, control = (orders[g] / groups.count(g) for g in ("free_delivery", "control"))
    assert answer("Q12") == pytest.approx({"free_delivery": free, "control": control, "lift": 100 * (free / control - 1)})


@pytest.mark.parametrize("row", ANSWERS, ids=lambda r: f"{r['q_id']}-{r['part']}")
def test_display_value_is_the_rounded_value(row):
    shown = row["display_value"].replace(",", "")
    decimals = {"orders": 0, "rows": 0, "orders per user": 4}.get(row["unit"], 2)
    assert len(shown.partition(".")[2]) == decimals
    assert abs(float(shown) - float(row["value"])) <= 0.5 * 10 ** -decimals + 1e-9


@pytest.mark.parametrize("q_id", QUESTIONS)
def test_answer_table_shows_the_same_values_and_sql(q_id):
    text = (ROOT / "report" / "answer_table.md").read_text(encoding="utf-8")
    line = next(l for l in text.splitlines() if l.startswith(f"| {q_id} |"))
    saved = [r for r in ANSWERS if r["q_id"] == q_id]
    expected = [f"{r['display_value']} {r['unit']}" if r["part"] == "all"
                else f"{r['part']}: {r['display_value']} {r['unit']}" for r in saved]
    assert line.split(" | ")[2].split("<br>") == expected
    section = re.search(rf"## {q_id}\n.*?```sql\n(.*?)\n```", text, flags=re.DOTALL).group(1)
    assert section == (ROOT / saved[0]["sql_file"]).read_text(encoding="utf-8").strip()
