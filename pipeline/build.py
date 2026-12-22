"""Rebuilds everything from the raw files. Run from the repo root: python -m pipeline.build

1. Creates two empty log tables, so a rerun never appends to old rows:
   - dq_log: what each cleaning step changed (rows before, affected, after).
   - clean_checks: what each step proved (rows checked, problems found).
2. Runs the files in sql/ in name order. Files that are still empty are skipped.
3. Stops with an error after the first file whose checks find a problem. Nothing is saved then.
4. Saves the log tables and the city map as CSV in outputs/.
"""

import os
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent

LOG_TABLES = """
    CREATE TABLE dq_log (step VARCHAR, issue VARCHAR, rule VARCHAR,
                         rows_before BIGINT, rows_affected BIGINT, rows_after BIGINT);
    CREATE TABLE clean_checks (step VARCHAR, check_name VARCHAR, rows_checked BIGINT, problems BIGINT);
"""

# File name in outputs/ and the query that fills it. rowid keeps the order the steps ran in.
EXPORTS = {
    "dq_log.csv": "SELECT * FROM dq_log ORDER BY rowid",
    "clean_checks.csv": "SELECT * FROM clean_checks ORDER BY rowid",
    "city_map.csv": "SELECT * FROM city_map_counts ORDER BY city, city_raw",
}


def run_sql_files(con):
    for path in sorted((ROOT / "sql").glob("*.sql")):
        sql = path.read_text(encoding="utf-8")
        if not sql.strip():
            continue
        con.execute(sql)
        failed = con.execute("SELECT step, check_name, problems FROM clean_checks WHERE problems > 0").fetchall()
        if failed:
            raise SystemExit(f"Build stopped at {path.name}. Failed checks (step, check, problems): {failed}")
        print(f"ran {path.name}")


def main():
    os.chdir(ROOT)  # the SQL files use paths relative to the repo root
    con = duckdb.connect()
    con.execute(LOG_TABLES)
    run_sql_files(con)
    for name, query in EXPORTS.items():
        # Text is quoted so the trailing space in 'hyderabad ' stays visible.
        con.execute(f"COPY ({query}) TO 'outputs/{name}' (HEADER, FORCE_QUOTE *)")
        print(f"wrote outputs/{name}")


if __name__ == "__main__":
    main()
