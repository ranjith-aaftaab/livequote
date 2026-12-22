"""T32, T33: Screen and Rule with the 35,000 EUR boundary and the small-job exception."""

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Event
from app.domain.screening_log import log_screening
from app.pricing.engine import PricingContext
from app.pricing.lines import ItemClass
from app.pricing.money import D
from app.screening.rules import Outcome, ScreeningInput, screen

G, Y = ItemClass.GREEN, ItemClass.YELLOW


def _inp(
    value: str,
    classes: list[ItemClass],
    design_h: str = "0",
    postcode: str = "90402",
    earliest: date | None = None,
    requested: date | None = None,
) -> ScreeningInput:
    return ScreeningInput("E1", D(value), classes, D(design_h), postcode, 0, earliest, requested)


def test_t32_small_custom_job_suggests_decline(ctx: PricingContext) -> None:
    result = screen(_inp("12000", [G, Y], design_h="6"), ctx.policy)
    assert result.outcome is Outcome.SUGGEST_DECLINE
    assert [h.rule_id for h in result.fired] == ["SCR-MIN-VALUE"]
    assert result.draft_message and result.needs_owner_approval


def test_t32_small_fully_standard_job_is_accepted(ctx: PricingContext) -> None:
    result = screen(_inp("12000", [G, G, G]), ctx.policy)
    assert result.outcome is Outcome.ACCEPT
    assert [h.rule_id for h in result.fired] == ["SCR-SMALL-STANDARD"]


def test_large_job_needs_deposit_and_capacity(ctx: PricingContext) -> None:
    result = screen(
        _inp("48000", [G, Y], earliest=date(2027, 3, 1), requested=date(2027, 2, 1)), ctx.policy
    )
    assert result.outcome is Outcome.ACCEPT_WITH_CONDITIONS
    assert {h.rule_id for h in result.fired} == {"SCR-DEPOSIT", "SCR-CAPACITY"}
    assert "start no earlier than 2027-03-01" in result.conditions


def test_outside_service_area_suggests_decline(ctx: PricingContext) -> None:
    result = screen(_inp("90000", [G], postcode="20095"), ctx.policy)
    assert result.outcome is Outcome.SUGGEST_DECLINE
    assert result.fired[0].rule_id == "SCR-GEO"


def test_t33_screening_logged_with_rule(ctx: PricingContext, session: Session) -> None:
    log_screening(session, "E1", screen(_inp("12000", [G, Y], design_h="6"), ctx.policy))
    ev = session.scalars(select(Event).where(Event.kind == "screening")).one()
    assert ev.payload["outcome"] == "SUGGEST_DECLINE"
    assert ev.payload["rules"] == ["SCR-MIN-VALUE"]
