"""Rebuilds everything from the raw files. Run from the repo root: python -m pipeline.build

1. Creates three empty log tables, so a rerun never appends to old rows:
   - dq_log: what each cleaning step changed (rows before, affected, after).
   - clean_checks: what each step proved (rows checked, problems found).
   - clean_counts: extra counts for the report that are not a change of rows.
2. Runs the files in sql/ in name order. The question files 30_q01 to 30_q12 only return an answer,
   so pipeline/answers.py runs them after the other files.
   pipeline/stats.py then runs the tests for the experiment, and pipeline/decision.py works out
   the numbers behind the CFO decision.
3. Stops with an error after the first step whose checks find a problem. Nothing is saved then.
4. Saves the cleaned orders, refunds and order margins as parquet in data/clean/, and the logs and
   summary tables as CSV in outputs/, and writes report/answer_table.md
   report/experiment_readout.md, and the report and CFO memo (pipeline/report.py).
"""

import os
from pathlib import Path

import duckdb

from pipeline import answers, decision, report, stats

ROOT = Path(__file__).resolve().parent.parent

LOG_TABLES = """
    CREATE TABLE dq_log (step VARCHAR, issue VARCHAR, rule VARCHAR,
                         rows_before BIGINT, rows_affected BIGINT, rows_after BIGINT);
    CREATE TABLE clean_checks (step VARCHAR, check_name VARCHAR, rows_checked BIGINT, problems BIGINT);
    CREATE TABLE clean_counts (step VARCHAR, measure VARCHAR, n BIGINT);
"""

# Tables made by pipeline/stats.py. Each one is saved as a CSV with the same name.
# Tables made by pipeline/decision.py are saved the same way.
EXPERIMENT_TABLES = ["experiment", "experiment_weekly", "experiment_balance", "night_day_spillover", "fee_scenario_by_city",
                     "experiment_by_city", "decision_support"]

# File name in outputs/ and the query that fills it. rowid keeps the order the steps ran in.
EXPORTS = {
    "dq_log.csv": "SELECT * FROM dq_log ORDER BY rowid",
    "clean_checks.csv": "SELECT * FROM clean_checks ORDER BY rowid",
    "clean_counts.csv": "SELECT * FROM clean_counts ORDER BY rowid",
    "city_map.csv": "SELECT * FROM city_map_counts ORDER BY city, city_raw",
    "utc_impact.csv": "SELECT * FROM utc_impact ORDER BY true_bucket, bucket_without_fix",
    "margin_waterfall.csv": "SELECT * FROM margin_waterfall ORDER BY step_no",
    "margin_by_band_city.csv": "SELECT * FROM margin_by_band_city ORDER BY hour_band, city",
    "margin_by_band.csv": "SELECT * FROM margin_by_band ORDER BY hour_band",
    "breakeven_by_city.csv": "SELECT * FROM breakeven_by_city ORDER BY city = 'All cities', city",
    "margin_sensitivity.csv": "SELECT * FROM margin_sensitivity ORDER BY definition_no, city = 'All cities', city, bucket",
    "answers.csv": "SELECT * FROM answers ORDER BY rowid",
    "answer_alternatives.csv": "SELECT * FROM answer_alternatives ORDER BY rowid",
    **{f"{name}.csv": f"SELECT * EXCLUDE (row_no) FROM {name} ORDER BY row_no" for name in EXPERIMENT_TABLES},
}

# Tables saved as data/clean/<name>.parquet, and the columns to sort by so the rows are in the same order on every run.
CLEAN_TABLES = {
    "orders_delivered": "order_id",
    "refunds": "order_id",
    "order_margin": "order_id",
    "store_nights": "store_id, night",
}


def stop_on_failed_checks(con, name):
    failed = con.execute("SELECT step, check_name, problems FROM clean_checks WHERE problems > 0").fetchall()
    if failed:
        raise SystemExit(f"Build stopped at {name}. Failed checks (step, check, problems): {failed}")


def run_sql_files(con):
    for path in sorted((ROOT / "sql").glob("*.sql")):
        if path.name.startswith("30_q"):
            continue
        con.execute(path.read_text(encoding="utf-8"))
        stop_on_failed_checks(con, path.name)
        print(f"ran {path.name}")


def main():
    os.chdir(ROOT)  # the SQL files use paths relative to the repo root
    con = duckdb.connect()
    con.execute(LOG_TABLES)
    run_sql_files(con)
    answers.add_answers(con)
    stop_on_failed_checks(con, "the 12 questions")
    stats.add_experiment(con)
    stop_on_failed_checks(con, "the experiment readout")
    decision.add_decision(con)
    stop_on_failed_checks(con, "the decision numbers")
    for name, sort_by in CLEAN_TABLES.items():
        con.execute(f"COPY (SELECT * FROM {name} ORDER BY {sort_by}) TO 'data/clean/{name}.parquet' (FORMAT parquet)")
        print(f"wrote data/clean/{name}.parquet")
    for name, query in EXPORTS.items():
        # Text is quoted so the trailing space in 'hyderabad ' stays visible.
        con.execute(f"COPY ({query}) TO 'outputs/{name}' (HEADER, FORCE_QUOTE *)")
        print(f"wrote outputs/{name}")
    answers.write_answer_table(con)
    print("wrote report/answer_table.md")
    stats.write_readout()
    print("wrote report/experiment_readout.md")
    report.write_report()
    print("wrote report/cfo_memo.md, report/report.md and report/report.html (run python -m pipeline.report for the PDF)")


if __name__ == "__main__":
    main()
