"""Checks the experiment readout. Run python -m pipeline.build first, then python -m pytest.

The per-customer table is built again here from the saved files, and the main results are worked out
a second time with plain formulas instead of the functions in pipeline/stats.py.
"""

import csv
from pathlib import Path

import numpy as np
import pytest

from pipeline import stats

ROOT = Path(__file__).resolve().parent.parent


def read_output(name):
    with open(ROOT / "outputs" / f"{name}.csv", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def effect(metric):
    return next(r for r in read_output("experiment") if r["metric"] == metric)


@pytest.fixture(scope="module")
def groups(con):
    """Night orders per assigned customer, one array per group."""
    rows = con.execute("""
        SELECT e.experiment_group, count(o.order_id)
        FROM raw_experiment_assignment e
        LEFT JOIN orders_delivered o ON o.customer_id = e.customer_id AND o.is_night AND o.since_launch
        GROUP BY e.customer_id, e.experiment_group ORDER BY e.customer_id""").fetchall()
    return {g: np.array([n for group, n in rows if group == g]) for g in ("free_delivery", "control")}


def test_q12_equals_the_primary_metric():
    q12 = {r["part"]: float(r["value"]) for r in read_output("answers") if r["q_id"] == "Q12"}
    row = effect("night_orders_per_user")
    assert [float(row["treatment"]), float(row["control"]), float(row["lift_pct"])] == pytest.approx(
        [q12["free_delivery"], q12["control"], q12["lift"]], abs=1e-6)


def test_group_sizes_sum_to_all_assigned_customers():
    size = next(r for r in read_output("experiment_balance") if r["check"] == "group size")
    assert float(size["treatment"]) + float(size["control"]) == 42000


def test_weekly_night_orders_sum_to_the_total(con):
    weekly = {r["period"]: r for r in read_output("experiment_weekly")}
    for group, column in (("free_delivery", "orders_treatment"), ("control", "orders_control")):
        total = con.execute("SELECT count(*) FROM order_margin WHERE is_night AND experiment_group = ?", [group]).fetchone()[0]
        assert sum(float(weekly[f"week {w}"][column]) for w in range(1, 9)) == total
        assert float(weekly["weeks 1-4"][column]) + float(weekly["weeks 5-8"][column]) == total


def test_same_seed_gives_the_same_interval(groups):
    first = stats.bootstrap_lift_ci(groups["free_delivery"], groups["control"])
    again = stats.bootstrap_lift_ci(groups["free_delivery"], groups["control"])
    other_seed = stats.bootstrap_lift_ci(groups["free_delivery"], groups["control"], seed=1)
    assert list(first) == list(again)
    assert list(first) != list(other_seed)
    row = effect("night_orders_per_user")
    assert list(first) == pytest.approx([float(row["lift_ci_low_pct"]), float(row["lift_ci_high_pct"])], abs=1e-6)


def test_bootstrap_interval_agrees_with_a_formula(groups):
    # Second method: the log of a ratio is close to normal, so its CI needs no resampling.
    t, c = groups["free_delivery"], groups["control"]
    log_ratio = np.log(t.mean() / c.mean())
    se = np.sqrt(t.var(ddof=1) / len(t) / t.mean() ** 2 + c.var(ddof=1) / len(c) / c.mean() ** 2)
    by_formula = [100 * (np.exp(log_ratio + s * 1.96 * se) - 1) for s in (-1, 1)]
    row = effect("night_orders_per_user")
    assert [float(row["lift_ci_low_pct"]), float(row["lift_ci_high_pct"])] == pytest.approx(by_formula, abs=0.5)


def test_difference_interval_by_hand(groups):
    t, c = groups["free_delivery"], groups["control"]
    difference = t.mean() - c.mean()
    se = np.sqrt(t.var(ddof=1) / len(t) + c.var(ddof=1) / len(c))
    row = effect("night_orders_per_user")
    assert float(row["difference"]) == pytest.approx(difference)
    assert [float(row["diff_ci_low"]), float(row["diff_ci_high"])] == pytest.approx(
        [difference - 1.96 * se, difference + 1.96 * se], abs=0.0001)


def test_holm_p_values_by_hand():
    rows = [r for r in read_output("experiment") if r["role"] == "secondary"]
    ordered = sorted(rows, key=lambda r: float(r["p_value"]))
    expected = 0
    for i, r in enumerate(ordered):
        expected = max(expected, min(1, float(r["p_value"]) * (len(ordered) - i)))
        assert float(r["holm_p_value"]) == pytest.approx(expected), r["metric"]


def test_scenario_scales_control_orders_to_the_whole_city():
    for period in ("weeks 1-8", "weeks 7-8"):
        rows = {r["city"]: r for r in read_output("fee_scenario_by_city") if r["period"] == period}
        total = rows.pop("All cities")
        for r in rows.values():
            scaled = float(r["control_night_orders"]) * float(r["assigned_customers"]) / float(r["control_customers"])
            assert float(r["scenario_night_orders"]) == pytest.approx(scaled)
        assert float(total["assigned_customers"]) == 42000
        assert float(total["scenario_night_orders"]) == pytest.approx(sum(float(r["scenario_night_orders"]) for r in rows.values()))


def test_readout_shows_the_saved_numbers():
    text = (ROOT / "report" / "experiment_readout.md").read_text(encoding="utf-8")
    for r in [effect("night_orders_per_user"), effect("break_even_lift"), *read_output("experiment_weekly")]:
        assert f"{float(r['lift_pct']):.2f}% (95% CI {float(r['lift_ci_low_pct']):.2f}% to {float(r['lift_ci_high_pct']):.2f}%)" in text
    assert "scenario, not a measured result" in text
    assert "fell to zero" not in text
