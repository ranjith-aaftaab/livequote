"""Screen and Rule (Sull and Eisenhardt, 2012): deterministic enquiry screening.

The engine only recommends. The owner decides.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum

from app.pricing.catalogue import Policy
from app.pricing.lines import ItemClass


class Outcome(StrEnum):
    ACCEPT = "ACCEPT"
    ACCEPT_WITH_CONDITIONS = "ACCEPT_WITH_CONDITIONS"
    SUGGEST_DECLINE = "SUGGEST_DECLINE"


@dataclass(frozen=True)
class ScreeningInput:
    enquiry_id: str
    estimated_value: Decimal
    item_classes: Sequence[ItemClass]
    custom_design_hours: Decimal
    postcode: str
    missing_parameters: int
    earliest_start: date | None
    requested_start: date | None


@dataclass(frozen=True)
class RuleHit:
    rule_id: str
    message: str


@dataclass(frozen=True)
class ScreeningResult:
    outcome: Outcome
    fired: tuple[RuleHit, ...]
    conditions: tuple[str, ...]
    draft_message: str | None
    needs_owner_approval: bool = True


def is_standard_small_job(inp: ScreeningInput) -> bool:
    """Tension 3: small jobs are welcome if fully standard and need zero custom design hours."""
    return (
        bool(inp.item_classes)
        and all(c is ItemClass.GREEN for c in inp.item_classes)
        and inp.custom_design_hours == 0
    )


DECLINE_TEXT = (
    "Thank you for your enquiry. For projects of this size and type we are not the best fit "
    "at the moment. We recommend asking a local joinery that specialises in smaller custom "
    "work. If your plans grow or you need standard fittings from our range, we are glad to help."
)


def screen(inp: ScreeningInput, policy: Policy) -> ScreeningResult:
    fired: list[RuleHit] = []
    conditions: list[str] = []
    decline = False
    if not inp.postcode.startswith(policy.service_postcode_prefixes):
        fired.append(RuleHit("SCR-GEO", f"postcode {inp.postcode} outside the service area"))
        decline = True
    if inp.estimated_value < policy.min_project_value:
        if is_standard_small_job(inp):
            fired.append(
                RuleHit(
                    "SCR-SMALL-STANDARD",
                    f"below {policy.min_project_value} EUR but all items standard catalogue, "
                    "no custom design hours",
                )
            )
        else:
            fired.append(
                RuleHit(
                    "SCR-MIN-VALUE",
                    f"estimated {inp.estimated_value} EUR is below the "
                    f"{policy.min_project_value} EUR boundary and needs custom work",
                )
            )
            decline = True
    if inp.missing_parameters:
        fired.append(
            RuleHit("SCR-PARAMS", f"{inp.missing_parameters} parameters missing, questions drafted")
        )
        conditions.append("customer answers the drafted questions before a precise quote")
    if inp.estimated_value >= policy.min_project_value:
        fired.append(RuleHit("SCR-DEPOSIT", f"deposit of {policy.deposit_percent:.0%} required"))
        conditions.append(f"deposit {policy.deposit_percent:.0%} on acceptance")
    if inp.earliest_start and inp.requested_start and inp.earliest_start > inp.requested_start:
        fired.append(
            RuleHit(
                "SCR-CAPACITY",
                f"earliest feasible start {inp.earliest_start} is "
                f"after the requested {inp.requested_start}",
            )
        )
        conditions.append(f"start no earlier than {inp.earliest_start.isoformat()}")
    if decline:
        return ScreeningResult(Outcome.SUGGEST_DECLINE, tuple(fired), (), DECLINE_TEXT)
    outcome = Outcome.ACCEPT_WITH_CONDITIONS if conditions else Outcome.ACCEPT
    if not fired:
        fired.append(RuleHit("SCR-OK", "all screening rules passed"))
    return ScreeningResult(outcome, tuple(fired), tuple(conditions), None)
