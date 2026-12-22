"""Impact model: gross margin, leak, overhead and net margin as separate, reconciling steps.

Every input carries a tag: [A] working assumption or [P] proof (literature or measured).
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass, replace
from decimal import Decimal
from pathlib import Path
from typing import Any

import numpy as np

from app.paths import SEED_DIR
from app.pricing.money import D, cents


@dataclass(frozen=True)
class Inputs:
    major_project_value: Decimal
    small_job_value: Decimal
    small_quotes_per_year: Decimal
    win_rate: Decimal
    gross_margin: Decimal
    leak_points: Decimal
    fixed_overhead: Decimal
    subscription_per_year: Decimal
    project_lead_cost: Decimal
    hours_per_manual_quote: Decimal
    founder_hour_value: Decimal


@dataclass(frozen=True)
class Scenario:
    key: str
    label: str
    streams: int
    small_quotes_per_year: Decimal
    win_rate_uplift: Decimal
    residual_leak: Decimal
    gross_margin: Decimal
    subscription: bool
    project_lead: bool


@dataclass(frozen=True)
class Result:
    key: str
    label: str
    major_revenue: Decimal
    small_jobs: Decimal
    small_revenue: Decimal
    revenue: Decimal
    gross_profit: Decimal
    leak_cost: Decimal
    overhead: Decimal
    subscription: Decimal
    project_lead: Decimal
    net_profit: Decimal
    gross_margin: Decimal
    margin_after_leak: Decimal
    net_margin: Decimal
    steps: tuple[str, ...]


def load_config(path: Path = SEED_DIR / "economics.json") -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def inputs_from(config: Mapping[str, Any], overrides: Mapping[str, str] | None = None) -> Inputs:
    values = {k: D(v["value"]) for k, v in config["inputs"].items()}
    for key, value in (overrides or {}).items():
        if key in values:
            values[key] = D(value)
    return Inputs(**values)


def scenarios_from(config: Mapping[str, Any]) -> list[Scenario]:
    return [
        Scenario(
            key,
            s["label"],
            int(s["streams"]),
            D(s["small_quotes_per_year"]),
            D(s["win_rate_uplift"]),
            D(s["residual_leak"]),
            D(s["gross_margin"]),
            bool(s["subscription"]),
            bool(s["project_lead"]),
        )
        for key, s in config["scenarios"].items()
    ]


def scale_scenario(sc: Scenario, inp: Inputs, base: Inputs) -> Scenario:
    """Apply edited inputs: quotes scale relative to the baseline input, leak and margin shift."""
    quotes = sc.small_quotes_per_year * inp.small_quotes_per_year / base.small_quotes_per_year
    leak = sc.residual_leak * inp.leak_points / base.leak_points
    margin = sc.gross_margin + (inp.gross_margin - base.gross_margin)
    return replace(sc, small_quotes_per_year=quotes, residual_leak=leak, gross_margin=margin)


def evaluate(sc: Scenario, inp: Inputs) -> Result:
    win = inp.win_rate * (1 + sc.win_rate_uplift)
    small_jobs = sc.small_quotes_per_year * win
    major = inp.major_project_value * sc.streams
    small = small_jobs * inp.small_job_value
    revenue = major + small
    gross = revenue * sc.gross_margin
    leak = revenue * sc.residual_leak
    sub = inp.subscription_per_year if sc.subscription else D(0)
    lead = inp.project_lead_cost if sc.project_lead else D(0)
    net = gross - leak - inp.fixed_overhead - sub - lead
    steps = (
        f"Revenue = {sc.streams} x {inp.major_project_value} + {sc.small_quotes_per_year:.1f} "
        f"quotes x {win:.4f} win rate x {inp.small_job_value} = {cents(revenue)}",
        f"Gross profit = {cents(revenue)} x {sc.gross_margin} = {cents(gross)}",
        f"Leak = {cents(revenue)} x {sc.residual_leak:.4f} = {cents(leak)}",
        f"Net profit = {cents(gross)} - {cents(leak)} - overhead {inp.fixed_overhead} - "
        f"subscription {sub} - project lead {lead} = {cents(net)}",
    )
    return Result(
        sc.key,
        sc.label,
        cents(major),
        small_jobs,
        cents(small),
        cents(revenue),
        cents(gross),
        cents(leak),
        inp.fixed_overhead,
        sub,
        lead,
        cents(net),
        sc.gross_margin,
        sc.gross_margin - sc.residual_leak,
        (net / revenue).quantize(D("0.0001")),
        steps,
    )


def run_scenarios(
    config: Mapping[str, Any], overrides: Mapping[str, str] | None = None
) -> list[Result]:
    base = inputs_from(config)
    inp = inputs_from(config, overrides)
    return [evaluate(scale_scenario(sc, inp, base), inp) for sc in scenarios_from(config)]


def reconciles(r: Result) -> bool:
    """T37: gross, leak, overhead and net must reconcile to the cent."""
    lhs = r.gross_profit - r.leak_cost - r.overhead - r.subscription - r.project_lead
    margin_ok = abs(r.net_margin - r.net_profit / r.revenue) < D("0.0001")
    return abs(lhs - r.net_profit) <= D("0.01") and margin_ok


@dataclass(frozen=True)
class TornadoBar:
    name: str
    low: Decimal
    high: Decimal
    swing: Decimal


DEFAULT_SPREAD = D("0.2")
SENSITIVE = (
    "gross_margin",
    "leak_points",
    "win_rate",
    "small_quotes_per_year",
    "small_job_value",
    "fixed_overhead",
    "major_project_value",
    "project_lead_cost",
)


def tornado(
    config: Mapping[str, Any], scenario: str = "s1", spread: Decimal = DEFAULT_SPREAD, top: int = 5
) -> list[TornadoBar]:
    """One-at-a-time +/- spread on each input; the five largest swings in net profit."""
    bars = []
    for name in SENSITIVE:
        value = inputs_from(config).__getattribute__(name)
        results = []
        for factor in (1 - spread, 1 + spread):
            res = run_scenarios(config, {name: str(value * factor)})
            results.append(next(r for r in res if r.key == scenario).net_profit)
        bars.append(TornadoBar(name, results[0], results[1], abs(results[1] - results[0])))
    return sorted(bars, key=lambda b: b.swing, reverse=True)[:top]


@dataclass(frozen=True)
class MonteCarlo:
    runs: int
    seed: int
    profit: tuple[Decimal, Decimal, Decimal]
    margin: tuple[Decimal, Decimal, Decimal]


def monte_carlo(config: Mapping[str, Any]) -> MonteCarlo:
    """Vectorised triangular sampling around Scenario 1. Fixed seed, so it is deterministic."""
    mc = config["monte_carlo"]
    rng = np.random.default_rng(int(mc["seed"]))
    n = int(mc["runs"])
    draws = {
        k: rng.triangular(float(a), float(m), float(b), n)
        for k, (a, m, b) in mc["triangular"].items()
    }
    inp = inputs_from(config)
    sc = next(s for s in scenarios_from(config) if s.key == mc["scenario"])
    revenue = float(inp.major_project_value) * sc.streams + (
        draws["small_quotes_per_year"] * draws["win_rate"] * draws["small_job_value"]
    )
    sub = float(inp.subscription_per_year) if sc.subscription else 0.0
    lead = float(inp.project_lead_cost) if sc.project_lead else 0.0
    profit = (
        revenue * (draws["gross_margin"] - draws["residual_leak"])
        - draws["fixed_overhead"]
        - sub
        - lead
    )
    margin = profit / revenue

    def pct(a: Any, q: float, places: str) -> Decimal:
        return D(f"{float(np.percentile(a, q)):.6f}").quantize(D(places))

    return MonteCarlo(
        n,
        int(mc["seed"]),
        (pct(profit, 10, "1"), pct(profit, 50, "1"), pct(profit, 90, "1")),
        (pct(margin, 10, "0.0001"), pct(margin, 50, "0.0001"), pct(margin, 90, "0.0001")),
    )


@dataclass(frozen=True)
class BreakEven:
    subscription_hours_per_year: Decimal
    lead_extra_revenue: Decimal
    lead_gate_margin: Decimal
    lead_gate_open: bool


def break_even(config: Mapping[str, Any]) -> BreakEven:
    """Subscription pays off after N founder hours per year; the hire needs extra revenue."""
    inp = inputs_from(config)
    results = {r.key: r for r in run_scenarios(config)}
    s2 = next(s for s in scenarios_from(config) if s.key == "s2")
    contribution = s2.gross_margin - s2.residual_leak
    return BreakEven(
        (inp.subscription_per_year / inp.founder_hour_value).quantize(D("0.1")),
        cents(inp.project_lead_cost / contribution),
        D("0.15"),
        results["s1"].net_margin > D("0.15"),
    )


def founder_hours_saved_per_week(
    manual_minutes: list[Decimal], tool_minutes: list[Decimal], quotes_per_year: Decimal
) -> Decimal | None:
    """[P] measured: mean minutes saved per quote x quotes per week. None until measured."""
    if not manual_minutes:
        return None
    saved = (sum(manual_minutes, D(0)) - sum(tool_minutes, D(0))) / len(manual_minutes)
    return (saved * quotes_per_year / 52 / 60).quantize(D("0.1"))
