"""T34-T36: finite capacity, buffer sizing and the earliest feasible start."""

from hypothesis import given, settings
from hypothesis import strategies as st

from app.capacity.planner import (
    RESOURCES,
    BufferStatus,
    Job,
    Phase,
    buffer_status,
    can_take,
    phases_from_labour,
    project_buffer,
    schedule,
)
from app.pricing.money import D

CAP = {"founders": D(50), "workshop": D(120), "fitters": D(120)}
FACTOR, CEILING = D("0.5"), D("0.85")


def job(job_id: str, start: int, drawings: int, workshop: int, install: int) -> Job:
    return Job(
        job_id,
        job_id,
        (
            Phase("drawings", "founders", D(drawings)),
            Phase("workshop", "workshop", D(workshop)),
            Phase("installation", "fitters", D(install)),
        ),
        start,
    )


phase_hours = st.integers(min_value=1, max_value=600)


@settings(max_examples=60, deadline=None)
@given(
    st.lists(
        st.tuples(st.integers(0, 20), phase_hours, phase_hours, phase_hours), min_size=1, max_size=8
    )
)
def test_t34_scheduler_never_exceeds_capacity(specs: list[tuple[int, int, int, int]]) -> None:
    jobs = [job(f"J{i}", *s) for i, s in enumerate(specs)]
    plan, _ = schedule(jobs, CAP, FACTOR, D(1), "half_removed_safety")
    for r in RESOURCES:
        assert all(load <= CAP[r] for load in plan.load[r])


def test_t35_buffer_matches_hand_computation() -> None:
    phases = [
        Phase("drawings", "founders", D(40)),
        Phase("workshop", "workshop", D(120)),
        Phase("installation", "fitters", D(80)),
    ]
    # aggressive = 50 percent: 20, 60, 40; removed safety = 20 + 60 + 40 = 120 h
    assert project_buffer(phases, FACTOR, "half_removed_safety") == D("60.0")  # 120 / 2
    # root square error: sqrt(20^2 + 60^2 + 40^2) = sqrt(5600) = 74.833 -> 74.8
    assert project_buffer(phases, FACTOR, "rss") == D("74.8")


def test_t36_can_take_is_deterministic_and_respects_ceiling() -> None:
    existing = [job("A", 0, 24, 440, 280), job("B", 2, 30, 600, 360)]
    new = job("NEW", 0, 40, 400, 240)
    first = can_take(existing, new, CAP, FACTOR, CEILING, "half_removed_safety")
    second = can_take(existing, new, CAP, FACTOR, CEILING, "half_removed_safety")
    assert first == second
    assert first.earliest_start_week is not None
    assert first.existing_projects_shifted == 0
    assert first.bottleneck_load_after >= first.bottleneck_load_before
    # Workshop: A needs 220 h at 40 h/week from week 1, B 300 h from week 3; with a 102 h
    # ceiling the new job's 40 h/week fits only once one of them has finished.
    assert first.earliest_start_week > 0


def test_buffer_status_fever_chart() -> None:
    assert buffer_status(D("0.5"), D("20"), D("60")) is BufferStatus.ON_TRACK
    assert buffer_status(D("0.2"), D("30"), D("60")) is BufferStatus.WATCH
    assert buffer_status(D("0.1"), D("50"), D("60")) is BufferStatus.ACT


def test_phases_from_priced_labour() -> None:
    labour = [
        {"rate_id": "LR-MASTER", "phase": "drawings", "hours": "6"},
        {"rate_id": "LR-JOURNEYMAN", "phase": "workshop", "hours": "20"},
        {"rate_id": "LR-FITTER", "phase": "installation", "hours": "14"},
    ]
    phases = phases_from_labour(labour)
    assert [p.phase for p in phases] == ["drawings", "workshop", "installation"]
    assert phases[0].safe_hours == D("10.0")  # 6 h drawings + 10 percent of 40 h management
