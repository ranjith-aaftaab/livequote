"""Buffer and Scale: a simplified, deterministic critical-chain model (Goldratt, 1997).

Each phase has a safe (padded) estimate. Planning uses the aggressive estimate; the removed
safety is pooled into one project buffer at the end of the chain. A finite-capacity scheduler
places phases week by week at full crew pace and never exceeds any resource's capacity.
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum

from app.pricing.money import D

RESOURCES = ("founders", "workshop", "fitters")
CREW_HOURS = {"founders": D(20), "workshop": D(40), "fitters": D(40)}
RATE_TO_RESOURCE = {
    "LR-MASTER": "founders",
    "LR-JOURNEYMAN": "workshop",
    "LR-MACHINE": "workshop",
    "LR-FITTER": "fitters",
    "LR-HELPER": "fitters",
    "LR-PAINTER": "fitters",
    "LR-ELEC": "fitters",
}
PHASE_ORDER = ("drawings", "workshop", "finishing", "installation")
HORIZON = 104


class BufferStatus(StrEnum):
    ON_TRACK = "On track"
    WATCH = "Watch"
    ACT = "Act"


@dataclass(frozen=True)
class Phase:
    phase: str
    resource: str
    safe_hours: Decimal


@dataclass(frozen=True)
class Job:
    job_id: str
    name: str
    phases: tuple[Phase, ...]
    start_week: int = 0


@dataclass(frozen=True)
class Placement:
    job_id: str
    phase: str
    resource: str
    hours: Decimal
    weeks: tuple[int, ...]


@dataclass
class Plan:
    capacity: dict[str, Decimal]
    load: dict[str, list[Decimal]] = field(default_factory=dict)
    placements: list[Placement] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.load:
            self.load = {r: [D(0)] * HORIZON for r in RESOURCES}

    def utilisation(self, resource: str, weeks: range) -> Decimal:
        cap = self.capacity[resource] * len(weeks)
        return (sum((self.load[resource][w] for w in weeks), D(0)) / cap).quantize(D("0.001"))

    def bottleneck(self, weeks: range) -> tuple[str, Decimal]:
        return max(((r, self.utilisation(r, weeks)) for r in RESOURCES), key=lambda p: p[1])


def aggressive(safe: Decimal, factor: Decimal) -> Decimal:
    return (safe * factor).quantize(D("0.1"))


def project_buffer(phases: Sequence[Phase], factor: Decimal, method: str) -> Decimal:
    """Half of the removed safety on the chain, or the root-square-error method."""
    removed = [p.safe_hours - aggressive(p.safe_hours, factor) for p in phases]
    if method == "rss":
        return D(str(round(math.sqrt(sum(float(r) ** 2 for r in removed)), 1)))
    return (sum(removed, D(0)) / 2).quantize(D("0.1"))


def _weeks_needed(hours: Decimal, crew: Decimal) -> int:
    return max(1, math.ceil(hours / crew))


def _fits(plan: Plan, job: Job, start: int, factor: Decimal, ceiling: Decimal) -> bool:
    week = start
    for p in job.phases:
        hours = aggressive(p.safe_hours, factor)
        n = _weeks_needed(hours, CREW_HOURS[p.resource])
        limit = plan.capacity[p.resource] * ceiling
        for w in range(week, week + n):
            if w >= HORIZON:
                return False
            per_week = min(CREW_HOURS[p.resource], hours - CREW_HOURS[p.resource] * (w - week))
            if plan.load[p.resource][w] + per_week > limit:
                return False
        week += n
    return True


def _place(plan: Plan, job: Job, start: int, factor: Decimal) -> int:
    week = start
    for p in job.phases:
        hours = aggressive(p.safe_hours, factor)
        n = _weeks_needed(hours, CREW_HOURS[p.resource])
        for w in range(week, week + n):
            plan.load[p.resource][w] += min(
                CREW_HOURS[p.resource], hours - CREW_HOURS[p.resource] * (w - week)
            )
        plan.placements.append(
            Placement(job.job_id, p.phase, p.resource, hours, tuple(range(week, week + n)))
        )
        week += n
    return week


def earliest_start(
    plan: Plan, job: Job, factor: Decimal, ceiling: Decimal, not_before: int = 0
) -> int | None:
    return next(
        (s for s in range(not_before, HORIZON) if _fits(plan, job, s, factor, ceiling)), None
    )


@dataclass(frozen=True)
class Scheduled:
    job_id: str
    start: int
    end: int
    buffer_hours: Decimal
    buffer_weeks: int


def schedule(
    jobs: Sequence[Job],
    capacity: Mapping[str, Decimal],
    factor: Decimal,
    ceiling: Decimal,
    method: str,
) -> tuple[Plan, list[Scheduled]]:
    """Place jobs in order, each at its earliest feasible week at or after its planned start."""
    plan = Plan(dict(capacity))
    out = []
    for job in jobs:
        start = earliest_start(plan, job, factor, ceiling, job.start_week)
        if start is None:
            raise ValueError(f"{job.job_id} does not fit in the planning horizon")
        end = _place(plan, job, start, factor)
        buffer = project_buffer(job.phases, factor, method)
        out.append(Scheduled(job.job_id, start, end, buffer, _weeks_needed(buffer, D(40))))
    return plan, out


@dataclass(frozen=True)
class CanTake:
    earliest_start_week: int | None
    end_week: int | None
    bottleneck: str
    bottleneck_load_before: Decimal
    bottleneck_load_after: Decimal
    existing_projects_shifted: int


def can_take(
    existing: Sequence[Job],
    new: Job,
    capacity: Mapping[str, Decimal],
    factor: Decimal,
    ceiling: Decimal,
    method: str,
) -> CanTake:
    """The new job only uses free capacity under the ceiling, so current projects keep dates."""
    plan, placed = schedule(existing, capacity, factor, D(1), method)
    window = range(0, 26)
    neck, before = plan.bottleneck(window)
    start = earliest_start(plan, new, factor, ceiling, new.start_week)
    end = _place(plan, new, start, factor) if start is not None else None
    after = plan.utilisation(neck, window)
    _, again = schedule(existing, capacity, factor, D(1), method)
    shifted = sum(1 for a, b in zip(placed, again, strict=True) if a.start != b.start)
    return CanTake(start, end, neck, before, after, shifted)


def buffer_status(
    chain_complete: Decimal, buffer_used: Decimal, buffer_hours: Decimal
) -> BufferStatus:
    """Fever-chart rule: buffer consumption compared with chain completion."""
    consumed = buffer_used / buffer_hours if buffer_hours else D(1)
    if consumed <= chain_complete:
        return BufferStatus.ON_TRACK
    if consumed <= chain_complete + D("0.33"):
        return BufferStatus.WATCH
    return BufferStatus.ACT


def phases_from_labour(labour: Sequence[Mapping[str, str]]) -> tuple[Phase, ...]:
    """Group priced labour hours (with rate ids and phases) into chain phases by resource."""
    totals: dict[tuple[str, str], Decimal] = {}
    for lab in labour:
        resource = RATE_TO_RESOURCE.get(lab["rate_id"], "workshop")
        key = (lab["phase"], resource)
        totals[key] = totals.get(key, D(0)) + D(lab["hours"])
    pm = sum(totals.values(), D(0)) * D("0.1")
    totals[("drawings", "founders")] = totals.get(("drawings", "founders"), D(0)) + pm
    ordered = sorted(
        totals.items(), key=lambda kv: PHASE_ORDER.index(kv[0][0]) if kv[0][0] in PHASE_ORDER else 9
    )
    return tuple(Phase(ph, res, hours.quantize(D("0.1"))) for (ph, res), hours in ordered)
