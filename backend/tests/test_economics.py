"""T29, T37: the impact model reproduces the interim deck and reconciles every step."""

from app.economics.model import (
    break_even,
    founder_hours_saved_per_week,
    load_config,
    monte_carlo,
    reconciles,
    run_scenarios,
    tornado,
)
from app.pricing.money import D

CONFIG = load_config()


def test_t29_scenarios_reproduce_deck() -> None:
    results = {r.key: r for r in run_scenarios(CONFIG)}
    targets = CONFIG["deck_targets"]
    for key, target in targets.items():
        r = results[key]
        assert abs(r.revenue - D(target["revenue"])) / D(target["revenue"]) < D("0.01"), key
        assert abs(r.net_profit - D(target["profit"])) / D(target["profit"]) < D("0.01"), key
        assert r.net_margin >= D(target["net_margin"]), key
    # The deck's headline figures are internally consistent: revenue x margin = profit
    assert results["baseline"].revenue * D("0.03") == results["baseline"].net_profit


def test_t29_monte_carlo_is_deterministic() -> None:
    a, b = monte_carlo(CONFIG), monte_carlo(CONFIG)
    assert a == b
    assert a.runs == 10000
    assert a.profit[0] < a.profit[1] < a.profit[2]


def test_t29_phase_gate_and_break_even() -> None:
    be = break_even(CONFIG)
    assert be.lead_gate_open  # scenario 1 net margin exceeds 15 percent
    assert be.subscription_hours_per_year == D("30.8")  # 2400 / 78
    assert be.lead_extra_revenue == D("375000.00")  # 75000 / (0.26 - 0.06)


def test_t37_margins_reconcile_in_every_scenario() -> None:
    for r in run_scenarios(CONFIG):
        assert reconciles(r), r.key
        assert r.margin_after_leak == r.gross_margin - (r.leak_cost / r.revenue)
    edited = run_scenarios(CONFIG, {"gross_margin": "0.22", "fixed_overhead": "40000"})
    assert all(reconciles(r) for r in edited)


def test_tornado_returns_five_sorted_bars() -> None:
    bars = tornado(CONFIG)
    assert len(bars) == 5
    assert [b.swing for b in bars] == sorted((b.swing for b in bars), reverse=True)
    assert bars[0].name == "gross_margin"


def test_hours_saved_needs_measurements() -> None:
    assert founder_hours_saved_per_week([], [], D(88)) is None
    # 360 min manual vs 60 min with the tool, 88 quotes a year: 300 x 88 / 52 / 60 = 8.5 h
    assert founder_hours_saved_per_week([D(360)], [D(60)], D(88)) == D("8.5")
