"""FREEZE step and the audited editor operations that touch the database."""

from dataclasses import replace
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Event, PriceOverride, Quote, QuoteVersion, record_event
from app.domain.serial import line_to_dict
from app.pricing.catalogue import Policy
from app.pricing.lines import Line
from app.pricing.money import D, cents
from app.pricing.quote import QuoteDraft, totals


class GuardError(ValueError):
    """A guardrail refused the action. The message is shown to the user as is."""


def override_unit_price(
    session: Session,
    quote_id: str,
    draft: QuoteDraft,
    *,
    line_id: str,
    new_price: Decimal,
    user: str,
    reason: str | None,
    policy: Policy,
    template_id: str = "",
) -> Line:
    index = next((i for i, ln in enumerate(draft.lines) if ln.line_id == line_id), None)
    if index is None:
        raise GuardError(f"line {line_id} not found")
    old = draft.lines[index]
    new_price = cents(new_price)
    change = abs(new_price - old.unit_price) / old.unit_price if old.unit_price else D(1)
    if change > policy.override_reason_threshold and not (reason and reason.strip()):
        raise GuardError(
            f"Price changes above {policy.override_reason_threshold:.0%} need a short reason"
        )
    session.add(
        PriceOverride(
            quote_id=quote_id,
            line_id=line_id,
            template_id=template_id,
            field="unit_price",
            original=str(old.unit_price),
            new=str(new_price),
            user=user,
            reason=reason,
        )
    )
    session.flush()
    updated = replace(
        old,
        unit_price=new_price,
        calculation=f"{old.calculation}; overridden by {user}: {new_price}",
    )
    draft.lines[index] = updated
    return updated


def override_qty(
    session: Session,
    quote_id: str,
    draft: QuoteDraft,
    *,
    line_id: str,
    new_qty: Decimal,
    user: str,
    reason: str | None,
    template_id: str = "",
) -> Line:
    index = next((i for i, ln in enumerate(draft.lines) if ln.line_id == line_id), None)
    if index is None:
        raise GuardError(f"line {line_id} not found")
    if new_qty <= 0:
        raise GuardError("Quantity must be positive. Remove the line instead.")
    old = draft.lines[index]
    session.add(
        PriceOverride(
            quote_id=quote_id,
            line_id=line_id,
            template_id=template_id,
            field="qty",
            original=str(old.qty),
            new=str(new_qty),
            user=user,
            reason=reason,
        )
    )
    session.flush()
    updated = replace(
        old, qty=new_qty, calculation=f"{old.calculation}; quantity set by {user}: {new_qty}"
    )
    draft.lines[index] = updated
    return updated


def approve_and_freeze(
    session: Session,
    quote: Quote,
    draft: QuoteDraft,
    user: str,
    policy: Policy,
    note: str = "baseline",
) -> QuoteVersion:
    """Owner approval freezes a new version. Blocked while anything is open or unsourced."""
    problems = draft.blockers()
    if problems:
        raise GuardError("Cannot approve: " + "; ".join(problems))
    latest = session.scalar(
        select(QuoteVersion.version)
        .where(QuoteVersion.quote_id == quote.id)
        .order_by(QuoteVersion.version.desc())
    )
    version = QuoteVersion(
        quote_id=quote.id,
        version=(latest or 0) + 1,
        lines=[line_to_dict(ln) for ln in draft.lines],
        net=str(totals(draft.lines, policy).net),
        frozen_by=user,
        note=note,
    )
    session.add(version)
    record_event(
        session,
        "quote",
        quote.id,
        "owner_approved",
        user=user,
        payload={"version": version.version},
    )
    quote.status = "approved"
    session.flush()
    return version


def mark_sent(session: Session, quote: Quote, user: str) -> None:
    """Guardrail 4: nothing reaches a customer without an owner approval event."""
    approved = session.scalar(
        select(Event).where(
            Event.entity == "quote", Event.entity_id == quote.id, Event.kind == "owner_approved"
        )
    )
    if approved is None:
        record_event(session, "guard", quote.id, "send_blocked_no_approval", user=user)
        raise GuardError("Cannot send: the owner has not approved this quote")
    record_event(session, "quote", quote.id, "sent", user=user)
    quote.status = "sent"
    session.flush()
