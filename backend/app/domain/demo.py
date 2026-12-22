"""Reset to the seed state. Seeding uses the same services as the UI, so it exercises them."""

from decimal import Decimal

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.db.models import Enquiry, Quote, drop_all, session_scope
from app.domain import projects, service
from app.domain.state import seed_enquiries, seed_reference_data
from app.pricing.money import D

SEED_USER = "seed"


def _prepare(enquiry: Enquiry, session: Session) -> None:
    list(service.extract_steps(session, enquiry))
    list(service.rough_steps(session, enquiry))
    service.screen_enquiry(session, enquiry)


def _quote(session: Session, e: Enquiry) -> Quote:
    quote = session.get(Quote, f"Q-{e.id[2:]}")
    if quote is None:
        raise RuntimeError(f"seed quote for {e.id} missing")
    return quote


def reset_demo(engine: Engine) -> None:
    drop_all(engine)
    with session_scope(engine) as session:
        seed_reference_data(session)
        enquiries = seed_enquiries(session)
        for e in enquiries:
            status = e.status
            if status == "new":
                continue
            _prepare(e, session)
            e.status = status if status != "in_progress" else "screened"
            if status == "declined":
                service.decide_screening(session, e, "decline", SEED_USER)
            else:
                service.decide_screening(session, e, "proceed", SEED_USER)
                e.status = status if status != "in_progress" else "screened"
            if status in ("quote_sent", "in_progress"):
                list(service.price_steps(session, e))
                quote = _quote(session, e)
                for item in quote.draft["items"]:
                    if item["item_class"] == "YELLOW":
                        service.edit_quote(
                            session,
                            quote,
                            {
                                "op": "resolve_item",
                                "item_ref": item["item_ref"],
                                "reason": "glass sizes confirmed with glazier (seed)",
                            },
                            SEED_USER,
                        )
                service.approve_quote(session, quote, SEED_USER)
                service.send_quote(session, quote, SEED_USER)
            if status == "in_progress":
                quote = _quote(session, e)
                project_id = service.accept_quote(session, quote.public_token, "Jana Sommer", True)
                _seed_changes(session, project_id)
        for e in enquiries:
            e.rough_at = None
            e.precise_at = None


def _seed_changes(session: Session, project_id: str) -> None:
    """One signed change near 8 percent, one pending change that triggers revision review."""
    view = projects.project_view(session, project_id)
    baseline = D(view["baseline_net"])
    (first,) = projects.add_journal(
        session, project_id, "LED lighting in the display case", SEED_USER
    )
    amount = (baseline * Decimal("0.08")).quantize(Decimal("0.01"))
    projects.price_change_manually(
        session,
        first,
        {
            "description": "LED lighting in display case, incl. driver and wiring",
            "qty": "1",
            "unit": "lump sum",
            "unit_price": str(amount),
            "reason": "electrician quote (seed)",
        },
        SEED_USER,
    )
    projects.approve_internal(session, first, SEED_USER)
    token = projects.project_view(session, project_id)["changes"][0]["public_token"]
    projects.approve_by_client(session, token, "Jana Sommer")
    projects.add_journal(session, project_id, "add one more display case like the other", SEED_USER)
