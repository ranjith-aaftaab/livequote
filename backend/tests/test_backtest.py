"""Backtest over the seed history: deterministic, all seed items GREEN, report fields present."""

from app.pricing.backtest import backtest_jobs, data_source
from app.pricing.reference import load_past_jobs
from tests.conftest import make_ctx


def test_backtest_reports_mape_and_bias() -> None:
    path, label = data_source()
    report = backtest_jobs(load_past_jobs(path), make_ctx())
    assert label == "fictional seed data"
    assert report["jobs"] == 15
    assert report["green_share"] == "1.0000"
    assert set(report["hours_bias_by_category"]) >= {"setup", "revisions"}
    # Seed actuals were simulated with overruns, so planned hours are biased low for
    # every overrun category except "none".
    biases = report["hours_bias_by_category"]
    assert all(float(v) < 0 for k, v in biases.items() if k != "none")
