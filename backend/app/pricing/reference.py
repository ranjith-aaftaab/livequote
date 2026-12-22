"""Reference-class data (Flyvbjerg, 2009): similar past jobs, rough range, overrun allowance."""

import csv
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.paths import SEED_DIR
from app.pricing.bom import check_params, numeric_names
from app.pricing.expr import evaluate
from app.pricing.money import D, cents
from app.pricing.templates import Template

SETUP_SUGGESTION_THRESHOLD = D("0.05")


@dataclass(frozen=True)
class PastJob:
    quote_id: str
    project_type: str
    description: str
    items: tuple[dict[str, object], ...]
    quoted_net: Decimal
    quoted_hours: Decimal
    quoted_material_cost: Decimal
    actual_hours: Decimal
    actual_material_cost: Decimal
    overrun_category: str

    def overrun(self, blended_rate: Decimal) -> Decimal:
        planned = self.quoted_hours * blended_rate + self.quoted_material_cost
        actual = self.actual_hours * blended_rate + self.actual_material_cost
        return (actual - planned) / planned


@dataclass(frozen=True)
class RoughRange:
    p20: Decimal
    median: Decimal
    p80: Decimal
    size_m2: Decimal
    neighbours: tuple[str, ...]


@dataclass(frozen=True)
class Allowance:
    project_type: str
    median_overrun: Decimal
    p80_overrun: Decimal
    sample_size: int


def load_past_jobs(path: Path = SEED_DIR / "past_quotes.csv") -> list[PastJob]:
    with path.open(newline="", encoding="utf-8") as fh:
        return [
            PastJob(
                r["quote_id"],
                r["project_type"],
                r["description"],
                tuple(json.loads(r["items_json"])),
                D(r["quoted_net"]),
                D(r["quoted_hours"]),
                D(r["quoted_material_cost"]),
                D(r["actual_hours"]),
                D(r["actual_material_cost"]),
                r["overrun_category"],
            )
            for r in csv.DictReader(fh)
        ]


def item_size(template: Template, params: Mapping[str, str], quantity: int) -> Decimal | None:
    """Footprint or face area in m2 used to scale reference prices. None if parameters missing."""
    check = check_params(template, params)
    if check.missing or check.invalid:
        return None
    return evaluate(template.size, numeric_names(check.resolved)) * quantity


def job_size(job: PastJob, templates: Mapping[str, Template]) -> Decimal:
    total = D(0)
    for item in job.items:
        params = item["params"]
        quantity = item["quantity"]
        if not isinstance(params, dict) or not isinstance(quantity, int):
            raise TypeError(f"malformed item in {job.quote_id}")
        total += item_size(templates[str(item["template_id"])], params, quantity) or D(0)
    return total


def similar_jobs(text: str, jobs: Sequence[PastJob], k: int = 5) -> list[tuple[PastJob, float]]:
    vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)
    corpus = [f"{j.project_type} {j.description}" for j in jobs]
    matrix = vectorizer.fit_transform([*corpus, text])
    scores = cosine_similarity(matrix[-1], matrix[:-1]).ravel()
    order = np.argsort(-scores, kind="stable")[:k]
    return [(jobs[int(i)], float(scores[int(i)])) for i in order]


def quantile(values: Sequence[Decimal], q: Decimal) -> Decimal:
    """Linear interpolation between order statistics (numpy's default), in Decimal."""
    ordered = sorted(values)
    pos = (len(ordered) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (pos - lo)


def rough_range(
    text: str,
    size_m2: Decimal,
    jobs: Sequence[PastJob],
    templates: Mapping[str, Template],
    k: int = 5,
) -> RoughRange:
    """Price per m2 of the k most similar jobs, scaled by enquiry size. Shown until precise."""
    neighbours = similar_jobs(text, jobs, k)
    rates = [j.quoted_net / job_size(j, templates) for j, _ in neighbours]
    return RoughRange(
        cents(size_m2 * quantile(rates, D("0.2"))),
        cents(size_m2 * quantile(rates, D("0.5"))),
        cents(size_m2 * quantile(rates, D("0.8"))),
        size_m2,
        tuple(j.quote_id for j, _ in neighbours),
    )


def blended_rate(labour_rates: Sequence[Decimal]) -> Decimal:
    return sum(labour_rates, D(0)) / len(labour_rates)


def reference_class_allowance(
    project_type: str, jobs: Sequence[PastJob], rate: Decimal
) -> Allowance:
    sample = [j.overrun(rate) for j in jobs if j.project_type == project_type]
    if not sample:
        sample = [j.overrun(rate) for j in jobs]
        project_type = "all"
    return Allowance(
        project_type,
        quantile(sample, D("0.5")).quantize(D("0.0001")),
        quantile(sample, D("0.8")).quantize(D("0.0001")),
        len(sample),
    )


def hidden_cost_suggestions(
    jobs: Sequence[PastJob], rate: Decimal, has_setup_line: bool
) -> list[str]:
    """Suggest a setup line only when the reference class shows setup overruns above threshold."""
    setup = [j.overrun(rate) for j in jobs if j.overrun_category == "setup"]
    if has_setup_line or not setup:
        return []
    median = quantile(setup, D("0.5"))
    if median <= SETUP_SUGGESTION_THRESHOLD:
        return []
    return [f"workshop_setup: {len(setup)} past jobs overran by a median of {median:.1%} on setup"]


def allowance_amount(net: Decimal, allowance: Allowance) -> Decimal:
    """Optional risk allowance at the median overrun; the owner adds or dismisses it."""
    return cents(net * max(allowance.median_overrun, D(0)))
