"""Answers the 12 questions. Called by pipeline/build.py after the cleaning and margin steps.

1. add_answers runs sql/30_q01.sql to 30_q12.sql. Every file returns the columns part, value, unit.
   The results go into the table answers, with the full value and a rounded display_value.
2. It checks that Q10 and Q11 agree with dq_log and that all 12 questions have an answer.
   The results go into clean_checks, and build.py stops if one fails.
3. write_answer_table writes report/answer_table.md. The question text comes from questions.md, the
   definition from the "What" line of the SQL file, and every number from the answers table.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Extra notes for answer_table.md. No numbers here: those come from the alternatives table.
NOTES = {
    "Q6": "Refunds are not part of this margin definition. outputs/margin_sensitivity.csv shows the margin with refunds subtracted.",
    "Q12": "The lift is computed from the unrounded values, so it can differ slightly from the rounded ones shown.",
}


def display(value, unit):
    """Rounds for reading only; the value column keeps full precision."""
    if unit in ("orders", "rows"):
        return f"{value:,.0f}"
    if unit == "orders per user":
        return f"{value:.4f}"
    return f"{value:,.2f}"


def question_files():
    """Returns pairs like ("Q1", path of 30_q01.sql), in question order."""
    return [(f"Q{int(p.stem[-2:])}", p) for p in sorted((ROOT / "sql").glob("30_q*.sql"))]


def add_answers(con):
    con.execute("""CREATE TABLE answers (q_id VARCHAR, part VARCHAR, value DOUBLE, display_value VARCHAR,
                                         unit VARCHAR, sql_file VARCHAR)""")
    for q_id, path in question_files():
        for part, value, unit in con.execute(path.read_text(encoding="utf-8")).fetchall():
            value = float(value)
            con.execute("INSERT INTO answers VALUES (?, ?, ?, ?, ?, ?)",
                        [q_id, part, value, display(value, unit), unit, f"sql/{path.name}"])

    con.execute("""CREATE TABLE answer_alternatives (q_id VARCHAR, label VARCHAR, alternative VARCHAR, part VARCHAR,
                                                     value DOUBLE, display_value VARCHAR, unit VARCHAR)""")
    for q_id, text, part, value, unit in con.execute("SELECT * FROM alternatives ORDER BY rowid").fetchall():
        con.execute("INSERT INTO answer_alternatives VALUES (?, 'alternative, not the answer', ?, ?, ?, ?, ?)",
                    [q_id, text, part, value, display(value, unit), unit])

    con.execute("""
        INSERT INTO clean_checks
        SELECT '30_answers', 'all 12 questions have an answer', count(DISTINCT q_id), abs(12 - count(DISTINCT q_id))
        FROM answers""")
    for q_id, step in [("Q10", "12_dedupe"), ("Q11", "10_timestamps")]:
        con.execute("""
            INSERT INTO clean_checks
            SELECT '30_answers', ? || ' equals the rows logged by ' || ?, 1,
                   CASE WHEN (SELECT value FROM answers WHERE q_id = ?)
                           = (SELECT sum(rows_affected) FROM dq_log WHERE step = ?) THEN 0 ELSE 1 END""",
                    [q_id, step, q_id, step])


def answer_text(rows):
    """Turns (part, display_value, unit) rows into one cell, one line per part.

    Numbers are written as on the dashboard: −₹21.52, 16.89%, 316,981 orders. The minus sign − goes before the ₹.
    Only the text changes here; answers.csv keeps its display_value and unit.
    """
    def with_unit(value, unit):
        sign, value = ("−", value[1:]) if value.startswith("-") else ("", value)
        if unit == "INR":
            return f"{sign}₹{value}"
        if unit == "%":
            return f"{sign}{value}%"
        return f"{sign}{value} {unit}"

    return "<br>".join(with_unit(value, unit) if part == "all" else f"{part}: {with_unit(value, unit)}"
                       for part, value, unit in rows)


def write_answer_table(con):
    text = (ROOT / "data" / "raw" / "questions.md").read_text(encoding="utf-8")
    questions = {f"Q{n}": q.strip() for n, q in re.findall(r"^(\d+)\. (.+)$", text, flags=re.MULTILINE)}
    table = ["| # | Question | Answer | Definition used |", "|---|---|---|---|"]
    details = []
    for q_id, path in question_files():
        sql = path.read_text(encoding="utf-8").strip()
        definition = re.match(r"-- What: (.+)", sql).group(1)
        rows = con.execute("SELECT part, display_value, unit FROM answers WHERE q_id = ? ORDER BY rowid", [q_id]).fetchall()
        table.append(f"| {q_id} | {questions[q_id]} | {answer_text(rows)} | {definition} |")

        details += [f"## {q_id}", "", f"`sql/{path.name}`", "", "```sql", sql, "```", ""]
        if q_id in NOTES:
            details += [f"Note: {NOTES[q_id]}", ""]
        names = con.execute("""SELECT alternative FROM answer_alternatives WHERE q_id = ?
                               GROUP BY alternative ORDER BY min(rowid)""", [q_id]).fetchall()
        for (name,) in names:
            alt = con.execute("""SELECT part, display_value, unit FROM answer_alternatives
                                 WHERE q_id = ? AND alternative = ? ORDER BY rowid""", [q_id, name]).fetchall()
            details += [f"Alternative, not the answer ({name}): {answer_text(alt).replace('<br>', ', ')}", ""]

    lines = ["# Answers to the 12 questions", "",
             "Written by `python -m pipeline.build`. Do not edit by hand. Full-precision values are in",
             "`outputs/answers.csv`; numbers are rounded here for reading only.", "",
             *table, "", "# Queries and footnotes", "", *details]
    (ROOT / "report" / "answer_table.md").write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8", newline="\n")
