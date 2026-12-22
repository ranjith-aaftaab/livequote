"""Phase B backtest: re-price historical jobs with today's engine and compare with actuals.

Uses data/intake/past_quotes.csv when it holds ShopfitCo rows, otherwise the fictional seed.
"""

import csv
import json
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from app.paths import INTAKE_DIR, REPORTS_DIR, SEED_DIR
from app.pricing.catalogue import load_labour, load_materials, load_policy
from app.pricing.engine import ItemRequest, PricingContext, classify
from app.pricing.lines import ItemClass, Line
from app.pricing.money import D
from app.pricing.quote import totals
from app.pricing.reference import PastJob, load_past_jobs
from app.pricing.templates import load_templates


def data_source() -> tuple[Path, str]:
    intake = INTAKE_DIR / "past_quotes.csv"
    if intake.exists():
        with intake.open(encoding="utf-8") as fh:
            if sum(1 for _ in csv.reader(fh)) > 1:
                return intake, "ShopfitCo intake data"
    return SEED_DIR / "past_quotes.csv", "fictional seed data"


def _pct(a: Decimal, b: Decimal) -> Decimal:
    return abs(a - b) / b if b else D(0)


def backtest_jobs(jobs: list[PastJob], ctx: PricingContext) -> dict[str, Any]:
    rows = []
    greens = items = 0
    bias: dict[str, list[Decimal]] = defaultdict(list)
    for job in jobs:
        lines: list[Line] = []
        for n, it in enumerate(job.items, 1):
            params = it["params"]
            quantity = it["quantity"]
            if not isinstance(params, dict) or not isinstance(quantity, int):
                raise TypeError(f"malformed item in {job.quote_id}")
            priced = classify(
                ItemRequest(
                    str(n),
                    job.description,
                    str(it["template_id"]),
                    params,
                    D("0.95"),
                    quantity=quantity,
                ),
                ctx,
            )
            items += 1
            greens += priced.classification.item_class is ItemClass.GREEN
            lines += priced.lines
        net = totals(lines, ctx.policy).net
        hours = sum((ln.qty for ln in lines if ln.unit == "h"), D(0))
        bias[job.overrun_category].append((hours - job.actual_hours) / job.actual_hours)
        rows.append(
            {
                "quote_id": job.quote_id,
                "category": job.overrun_category,
                "predicted_net": str(net),
                "quoted_net": str(job.quoted_net),
                "predicted_hours": str(hours),
                "actual_hours": str(job.actual_hours),
                "price_ape": str(_pct(net, job.quoted_net).quantize(D("0.0001"))),
                "hours_ape": str(_pct(hours, job.actual_hours).quantize(D("0.0001"))),
            }
        )
    count = D(len(rows))
    price_ape = sum((D(r["price_ape"]) for r in rows), D(0))
    hours_ape = sum((D(r["hours_ape"]) for r in rows), D(0))
    return {
        "jobs": len(rows),
        "mape_price": str((price_ape / count).quantize(D("0.0001"))),
        "mape_hours": str((hours_ape / count).quantize(D("0.0001"))),
        "hours_bias_by_category": {
            k: str((sum(v, D(0)) / len(v)).quantize(D("0.0001"))) for k, v in sorted(bias.items())
        },
        "green_share": str((D(greens) / D(items)).quantize(D("0.0001"))),
        "rows": rows,
    }


def main() -> None:
    path, label = data_source()
    ctx = PricingContext(
        load_templates(), load_materials(), load_labour(), load_policy(), date.today()
    )
    report = {"data": label, "source_file": path.name, **backtest_jobs(load_past_jobs(path), ctx)}
    REPORTS_DIR.mkdir(exist_ok=True)
    (REPORTS_DIR / "backtest.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(
        f"backtest ({label}): {report['jobs']} jobs, MAPE price {D(report['mape_price']):.1%}, "
        f"MAPE hours {D(report['mape_hours']):.1%}, green share "
        f"{D(report['green_share']):.0%}"
    )


if __name__ == "__main__":
    main()
