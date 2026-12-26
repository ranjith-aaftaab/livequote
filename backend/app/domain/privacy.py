"""DSGVO tooling (v3 section 3.8): per-customer export and anonymisation.

Invoices and the records needed to reproduce them are kept for the statutory retention period
(Art. 17(3)(b) DSGVO; German commercial and tax law). Append-only history (journal, events,
quote versions) is kept as the firm's audit trail; it is listed in the report so the owner can
answer the data subject accurately. Mutable personal fields are anonymised.
"""

import hashlib
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import (
    ChangeRow,
    Enquiry,
    Invoice,
    JournalEntry,
    ProjectRow,
    Quote,
    QuoteVersion,
    record_event,
)

EVIDENCE_KEYS = {"evidence", "quote", "source_text", "raw", "transcript"}


def _subject_ref(name: str) -> str:
    return "subject-" + hashlib.sha256(name.strip().lower().encode()).hexdigest()[:10]


def _enquiries(session: Session, name: str) -> list[Enquiry]:
    key = name.strip().lower()
    if not key:
        raise ValueError("Enter the customer name exactly as stored.")
    return list(session.scalars(select(Enquiry).where(func.lower(Enquiry.customer_name) == key)))


def _related(session: Session, enquiries: list[Enquiry]) -> dict[str, list[Any]]:
    quotes = [
        q for e in enquiries for q in session.scalars(select(Quote).where(Quote.enquiry_id == e.id))
    ]
    projects = [
        p
        for q in quotes
        for p in session.scalars(select(ProjectRow).where(ProjectRow.quote_id == q.id))
    ]
    pids = [p.id for p in projects]
    if not pids:
        return {"quotes": quotes, "projects": [], "invoices": [], "journal": [], "changes": []}
    return {
        "quotes": quotes,
        "projects": projects,
        "invoices": list(session.scalars(select(Invoice).where(Invoice.project_id.in_(pids)))),
        "journal": list(
            session.scalars(select(JournalEntry).where(JournalEntry.project_id.in_(pids)))
        ),
        "changes": list(session.scalars(select(ChangeRow).where(ChangeRow.project_id.in_(pids)))),
    }


def export_customer(session: Session, name: str, by: str) -> dict[str, Any]:
    enquiries = _enquiries(session, name)
    rel = _related(session, enquiries)
    versions = [
        {"quote_id": v.quote_id, "version": v.version, "net": v.net, "at": v.at.isoformat()}
        for q in rel["quotes"]
        for v in session.scalars(select(QuoteVersion).where(QuoteVersion.quote_id == q.id))
    ]
    record_event(
        session,
        "privacy",
        _subject_ref(name),
        "data_exported",
        user=by,
        payload={"enquiries": len(enquiries)},
    )
    return {
        "customer_name": name,
        "enquiries": [
            {
                "id": e.id,
                "title": e.title,
                "text": e.text,
                "postcode": e.postcode,
                "channel": e.channel,
                "created_at": e.created_at.isoformat(),
            }
            for e in enquiries
        ],
        "quotes": [
            {"id": q.id, "status": q.status, "created_at": q.created_at.isoformat()}
            for q in rel["quotes"]
        ],
        "quote_versions": versions,
        "projects": [{"id": p.id, "name": p.name} for p in rel["projects"]],
        "journal": [
            {"project_id": j.project_id, "text": j.text, "at": j.at.isoformat()}
            for j in rel["journal"]
        ],
        "change_items": [
            {"id": c.id, "project_id": c.project_id, "data": c.data} for c in rel["changes"]
        ],
        "invoices": [
            {"id": i.id, "number": i.number, "created_at": i.created_at.isoformat()}
            for i in rel["invoices"]
        ],
    }


def _strip(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            k: ("[anonymised]" if k in EVIDENCE_KEYS and isinstance(v, str) else _strip(v))
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [_strip(v) for v in value]
    return value


def anonymise_customer(session: Session, name: str, by: str) -> dict[str, Any]:
    enquiries = _enquiries(session, name)
    if not enquiries:
        raise ValueError("No customer with this exact name was found.")
    rel = _related(session, enquiries)
    invoiced = bool(rel["invoices"])
    ref = _subject_ref(name)
    for e in enquiries:
        e.text = "[anonymised]"
        e.extraction = _strip(e.extraction)
        if not invoiced:
            e.customer_name = f"Anonymised ({ref})"
            e.postcode = ""
    version_count = sum(
        len(list(session.scalars(select(QuoteVersion.id).where(QuoteVersion.quote_id == q.id))))
        for q in rel["quotes"]
    )
    report: dict[str, Any] = {
        "subject_ref": ref,
        "anonymised": {"enquiries": len(enquiries), "name_and_postcode": not invoiced},
        "retained_legal_duty": [i.number for i in rel["invoices"]],
        "retained_append_only": {
            "journal_entries": len(rel["journal"]),
            "quote_versions": version_count,
        },
        "note": (
            "Name and postcode are kept because invoices exist and must be retained; they will be "
            "anonymised when the retention period ends."
            if invoiced
            else "No invoices exist, so name and postcode were anonymised."
        ),
    }
    record_event(
        session,
        "privacy",
        ref,
        "customer_anonymised",
        user=by,
        payload={k: v for k, v in report.items() if k != "note"},
    )
    return report
