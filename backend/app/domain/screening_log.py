"""Every screening decision is logged with the rules that fired (T33)."""

from sqlalchemy.orm import Session

from app.db.models import Event, record_event
from app.screening.rules import ScreeningResult


def log_screening(session: Session, enquiry_id: str, result: ScreeningResult) -> Event:
    return record_event(
        session,
        "enquiry",
        enquiry_id,
        "screening",
        user="system",
        payload={
            "outcome": result.outcome.value,
            "rules": [h.rule_id for h in result.fired],
            "messages": [h.message for h in result.fired],
        },
    )
