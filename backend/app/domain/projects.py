"""Projects after acceptance: site journal, change gate, revision review and the invoice."""

import csv
from datetime import UTC, datetime
from io import StringIO
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import (
    ChangeRow,
    Enquiry,
    Event,
    Invoice,
    JournalEntry,
    PriceOverride,
    ProjectRow,
    Quote,
    QuoteVersion,
    display_name,
    record_event,
)
from app.domain import rule_extract
from app.domain.changes import ChangeItem, FrozenItem, Gate, Project, Scope, scope_check
from app.domain.llm_select import understand
from app.domain.quoting import GuardError
from app.domain.serial import line_from_dict, line_to_dict
from app.domain.state import build_ctx, settings
from app.llm.schemas import ChangeExtraction, ChangeIntent
from app.pricing.lines import ItemClass, Line, Reason
from app.pricing.money import D, cents
from app.pricing.quote import manual_line, totals
from app.pricing.reconcile import reconcile

CHANGE_PROMPT = (
    "Split this site note into separate change requests. For each give the action (add, "
    "replace_material, remove, move, other), words naming the existing item, the new item "
    "with parameters if something is added, the new material if one is named, and a verbatim "
    "evidence phrase."
)


def now() -> datetime:
    return datetime.now(UTC)


def create_project(session: Session, quote: Quote, version: QuoteVersion) -> ProjectRow:
    items = {i["item_ref"]: i for i in quote.draft["items"]}
    groups: dict[str, list[dict[str, Any]]] = {}
    for d in version.lines:
        groups.setdefault(d["item_ref"], []).append(d)
    baseline = [
        {
            "position": ref,
            "description": items.get(ref, {}).get("description", ls[0]["description"]),
            "template_id": items.get(ref, {}).get("template_id") or "",
            "params": items.get(ref, {}).get("params", {}),
            "quantity": items.get(ref, {}).get("quantity", 1),
            "labour": items.get(ref, {}).get("labour", []),
            "lines": ls,
        }
        for ref, ls in groups.items()
    ]
    e = session.get(Enquiry, quote.enquiry_id)
    row = ProjectRow(
        id=f"P-{quote.id[2:]}",
        quote_id=quote.id,
        name=e.title if e else quote.id,
        baseline=baseline,
    )
    session.add(row)
    if e is not None:
        e.status = "in_progress"
    session.flush()
    return row


def _intent_of(data: dict[str, Any]) -> ChangeIntent:
    return ChangeIntent.model_validate(data["intent"])


def change_from_row(row: ChangeRow) -> ChangeItem:
    d = row.data
    return ChangeItem(
        row.id,
        _intent_of(d),
        Scope(d["scope"]),
        ItemClass(d["item_class"]) if d.get("item_class") else None,
        tuple(Reason(r) for r in d.get("reasons", [])),
        [line_from_dict(ln) for ln in d.get("lines", [])],
        d.get("cites"),
        d.get("question"),
        Gate(row.gate),
        d.get("resolved_by"),
    )


def _change_data(c: ChangeItem, note: str) -> dict[str, Any]:
    return {
        "intent": c.intent.model_dump(),
        "scope": c.scope.value,
        "item_class": c.item_class.value if c.item_class else None,
        "reasons": [r.value for r in c.reasons],
        "lines": [line_to_dict(ln) for ln in c.lines],
        "cites": c.cites,
        "question": c.question,
        "resolved_by": c.resolved_by,
        "note": note,
    }


def load(session: Session, project_id: str) -> tuple[ProjectRow, Project, list[ChangeRow]]:
    row = session.get(ProjectRow, project_id)
    if row is None:
        raise GuardError("Project not found")
    baseline = [
        FrozenItem(
            b["position"],
            b["description"],
            b["template_id"],
            b["params"],
            int(b["quantity"]),
            tuple(line_from_dict(ln) for ln in b["lines"]),
        )
        for b in row.baseline
    ]
    rows = list(
        session.scalars(
            select(ChangeRow)
            .where(ChangeRow.project_id == project_id)
            .order_by(ChangeRow.at, ChangeRow.id)
        ).all()
    )
    ctx = build_ctx(session)
    project = Project(
        project_id,
        baseline,
        ctx.policy.revision_pause_threshold,
        [change_from_row(r) for r in rows],
        D(row.acknowledged_ratio),
        D(row.review_pending) if row.review_pending else None,
    )
    return row, project, rows


def _persist(session: Session, row: ProjectRow, project: Project, rows: list[ChangeRow]) -> None:
    by_id = {c.change_id: c for c in project.changes}
    for r in rows:
        c = by_id[r.id]
        r.gate = c.gate.value
        r.data = _change_data(c, r.data.get("note", ""))
    row.acknowledged_ratio = str(project.acknowledged_ratio)
    row.review_pending = (
        str(project.review_pending_ratio) if project.review_pending_ratio is not None else None
    )
    session.flush()


def add_journal(
    session: Session, project_id: str, text: str, author: str, audio_ref: str | None = None
) -> list[str]:
    """A supervisor note becomes change items: split, scope-checked, classified, priced."""
    _row, project, _ = load(session, project_id)
    ctx = build_ctx(session)
    entry = JournalEntry(project_id=project_id, text=text, audio_ref=audio_ref, author=author)
    session.add(entry)
    session.flush()
    extraction, info = understand(
        ChangeExtraction,
        CHANGE_PROMPT,
        text,
        [],
        lambda: rule_extract.extract_changes(text, ctx.templates),
    )
    count = session.scalar(select(func.count()).select_from(ChangeRow)) or 0
    ids = []
    for n, intent in enumerate(extraction.changes, start=1):
        cid = f"C-{count + n:03d}"
        c = scope_check(cid, intent, project.baseline, ctx)
        session.add(
            ChangeRow(
                id=cid,
                project_id=project_id,
                journal_id=entry.id,
                data=_change_data(c, f"from journal ({info.source})"),
                gate=c.gate.value,
                public_token=_token(),
            )
        )
        ids.append(cid)
    record_event(
        session,
        "project",
        project_id,
        "journal_processed",
        user=author,
        payload={"changes": ids, "source": info.source},
    )
    session.flush()
    return ids


def _token() -> str:
    import secrets

    return secrets.token_urlsafe(16)


def price_change_manually(session: Session, change_id: str, op: dict[str, Any], user: str) -> None:
    """A person prices a YELLOW or UNCLEAR change with an audited manual line."""
    crow = session.get(ChangeRow, change_id)
    if crow is None:
        raise GuardError("Change not found")
    row, project, rows = load(session, crow.project_id)
    c = next(x for x in project.changes if x.change_id == change_id)
    if c.gate is not Gate.BLOCKED:
        raise GuardError("Approved changes cannot be edited")
    ctx = build_ctx(session)
    reason = (op.get("reason") or "").strip()
    line = manual_line(
        f"{change_id}.m{len(c.lines) + 1}",
        change_id,
        description=op["description"],
        qty=D(op["qty"]),
        unit=op["unit"],
        unit_price=D(op["unit_price"]),
        user=user,
        reason=reason,
        policy=ctx.policy,
        at=now(),
    )
    sign = -1 if op.get("credit") else 1
    if sign < 0:
        line = Line(
            line.line_id,
            line.item_ref,
            line.description,
            -line.qty,
            line.unit,
            line.unit_cost,
            line.unit_price,
            line.source,
            line.calculation,
        )
    c.lines.append(line)
    if c.scope is Scope.UNCLEAR:
        c.scope = Scope.CREDIT if sign < 0 else Scope.NEW
        c.item_class = ItemClass.YELLOW
    c.resolved_by = user
    session.add(
        PriceOverride(
            quote_id=change_id,
            line_id=line.line_id,
            field="added",
            original="",
            new=str(line.total),
            user=user,
            reason=reason,
        )
    )
    _persist(session, row, project, rows)


def approve_internal(session: Session, change_id: str, user: str) -> None:
    crow = session.get(ChangeRow, change_id)
    if crow is None:
        raise GuardError("Change not found")
    row, project, rows = load(session, crow.project_id)
    c = next(x for x in project.changes if x.change_id == change_id)
    was_review = project.in_revision_review
    try:
        project.approve_internal(c)
    except GuardError as exc:
        if "Revision review" in str(exc):
            record_event(
                session,
                "guard",
                row.id,
                "revision_review_triggered",
                user="system",
                payload={
                    "change": change_id,
                    "ratio": str(project.revision_ratio().quantize(D("0.001"))),
                },
            )
        _persist(session, row, project, rows)
        # The review state must survive the refused request, so it is committed here.
        session.commit()
        raise
    if not was_review:
        record_event(session, "change", change_id, "owner_approved", user=user)
    _persist(session, row, project, rows)


def acknowledge_review(session: Session, project_id: str, user: str) -> None:
    row, project, rows = load(session, project_id)
    project.acknowledge_revision_review()
    record_event(
        session,
        "project",
        project_id,
        "revision_review_acknowledged",
        user=user,
        payload={"ratio": str(project.acknowledged_ratio.quantize(D("0.001")))},
    )
    _persist(session, row, project, rows)


def public_change(session: Session, tok: str) -> dict[str, Any]:
    crow = session.scalar(select(ChangeRow).where(ChangeRow.public_token == tok))
    if crow is None or crow.gate == Gate.BLOCKED.value:
        raise GuardError("This change link is not valid yet.")
    row, project, _ = load(session, crow.project_id)
    c = change_from_row(crow)
    before = next((b for b in project.baseline if b.position == c.cites), None)
    hours = sum((ln.qty for ln in c.lines if ln.unit == "h"), D(0))
    record_event(session, "change", crow.id, "customer_viewed", user="customer")
    return {
        "change_id": crow.id,
        "project": row.name,
        "gate": crow.gate,
        "request": c.intent.evidence,
        "scope": c.scope.value,
        "before": before.description if before else None,
        "before_total": str(before.net) if before else None,
        "lines": [line_to_dict(ln) for ln in c.lines],
        "price": str(c.delta),
        "schedule_impact_days": int((hours / 8).to_integral_value()) if hours > 0 else 0,
        "reason": crow.data.get("note", ""),
        "company": settings(session)["company"]["name"],
    }


def approve_by_client(session: Session, tok: str, name: str) -> None:
    crow = session.scalar(select(ChangeRow).where(ChangeRow.public_token == tok))
    if crow is None:
        raise GuardError("This change link is not valid.")
    if not name.strip():
        raise GuardError("Please enter your name.")
    row, project, rows = load(session, crow.project_id)
    c = next(x for x in project.changes if x.change_id == crow.id)
    project.approve_by_client(c)
    record_event(
        session,
        "change",
        crow.id,
        "customer_approved",
        user=f"customer:{name}",
        payload={"delta": str(c.delta)},
    )
    _persist(session, row, project, rows)
    latest = session.scalars(
        select(QuoteVersion)
        .where(QuoteVersion.quote_id == row.quote_id)
        .order_by(QuoteVersion.version.desc())
    ).first()
    lines = project.invoice_lines()
    session.add(
        QuoteVersion(
            quote_id=row.quote_id,
            version=(latest.version if latest else 0) + 1,
            lines=[line_to_dict(ln) for ln in lines],
            net=str(totals(lines, build_ctx(session).policy).net),
            frozen_by=f"customer:{name}",
            note=f"signed change {crow.id}",
        )
    )
    session.flush()


def ask_question(session: Session, tok: str, question: str) -> None:
    crow = session.scalar(select(ChangeRow).where(ChangeRow.public_token == tok))
    if crow is None or not question.strip():
        raise GuardError("Please enter a question.")
    record_event(
        session,
        "change",
        crow.id,
        "customer_question",
        user="customer",
        payload={"question": question.strip()[:1000]},
    )
    session.flush()


def project_view(session: Session, project_id: str) -> dict[str, Any]:
    row, project, rows = load(session, project_id)
    journal = session.scalars(
        select(JournalEntry).where(JournalEntry.project_id == project_id).order_by(JournalEntry.id)
    ).all()
    by_row = {r.id: r for r in rows}
    changes = []
    for c in project.changes:
        r = by_row[c.change_id]
        changes.append(
            {
                "id": c.change_id,
                "lane": c.lane.value,
                "scope": c.scope.value,
                "item_class": c.item_class.value if c.item_class else None,
                "reasons": [x.value for x in c.reasons],
                "gate": c.gate.value,
                "work_allowed": c.work_allowed,
                "request": c.intent.evidence,
                "action": c.intent.action.value,
                "cites": c.cites,
                "question": c.question,
                "delta": str(c.delta),
                "lines": [line_to_dict(ln) for ln in c.lines],
                "resolved_by": c.resolved_by,
                "public_token": r.public_token if c.gate is not Gate.BLOCKED else None,
                "at": r.at.isoformat(),
                "journal_id": r.journal_id,
            }
        )
    invoices = session.scalars(select(Invoice).where(Invoice.project_id == project_id)).all()
    return {
        "id": row.id,
        "name": row.name,
        "quote_id": row.quote_id,
        "baseline": [
            {"position": b.position, "description": b.description, "total": str(b.net)}
            for b in project.baseline
        ],
        "baseline_net": str(cents(project.baseline_net)),
        "current_net": str(cents(project.current_net)),
        "change_pct": str(project.change_pct),
        "revision_ratio": str(project.revision_ratio().quantize(D("0.001"))),
        "revision_threshold": str(project.revision_pause_threshold),
        "in_revision_review": project.in_revision_review,
        "journal": [
            {
                "id": j.id,
                "text": j.text,
                "author": display_name(session, j.author),
                "audio_ref": j.audio_ref,
                "at": j.at.isoformat(),
            }
            for j in journal
        ],
        "changes": changes,
        "invoices": [i.id for i in invoices],
    }


# Invoice -----------------------------------------------------------------------------------


def create_invoice(session: Session, project_id: str, deduct_deposit: bool, user: str) -> Invoice:
    row, project, _ = load(session, project_id)
    ctx = build_ctx(session)
    count = session.scalar(select(func.count()).select_from(Invoice)) or 0
    lines = project.invoice_lines()
    baseline_gross = totals([ln for b in project.baseline for ln in b.lines], ctx.policy).gross
    deposit = cents(baseline_gross * ctx.policy.deposit_percent) if deduct_deposit else D(0)
    no_charge = [
        {"change_id": c.change_id, "request": c.intent.evidence, "cites": c.cites}
        for c in project.no_charge_items()
    ]
    inv = Invoice(
        id=f"I-{project_id[2:]}-{count + 1}",
        project_id=project_id,
        number=f"INV-{now().year}-{count + 1:04d}",
        lines=[line_to_dict(ln) for ln in lines],
        no_charge=no_charge,
        deposit=str(deposit),
        service_period=f"{row.created_at.date().isoformat()} to {now().date().isoformat()}",
    )
    session.add(inv)
    record_event(session, "invoice", inv.id, "draft_created", user=user)
    e = session.scalar(
        select(Enquiry).join(Quote, Quote.enquiry_id == Enquiry.id).where(Quote.id == row.quote_id)
    )
    if e is not None:
        e.status = "invoiced"
    session.flush()
    return inv


def invoice_view(session: Session, inv: Invoice) -> dict[str, Any]:
    _, project, _ = load(session, inv.project_id)
    ctx = build_ctx(session)
    lines = [line_from_dict(d) for d in inv.lines]
    t = totals(lines, ctx.policy)
    baseline = [ln for b in project.baseline for ln in b.lines]
    deltas = [ln for c in project.approved() for ln in c.lines]
    expected = sum((ln.total for ln in baseline + deltas), D(0))
    difference = t.net - expected
    changes = []
    for c in project.approved():
        ev = session.scalars(
            select(Event).where(Event.entity_id == c.change_id, Event.kind == "customer_approved")
        ).first()
        changes.append(
            {
                "change_id": c.change_id,
                "request": c.intent.evidence,
                "delta": str(c.delta),
                "approved_by": ev.user if ev else "",
                "approved_at": ev.at.isoformat() if ev else "",
            }
        )
    overrides = session.scalars(
        select(PriceOverride).where(PriceOverride.quote_id == inv.id).order_by(PriceOverride.id)
    ).all()
    deposit = D(inv.deposit)
    return {
        "id": inv.id,
        "number": inv.number,
        "project_id": inv.project_id,
        "lines": inv.lines,
        "no_charge": inv.no_charge,
        "approved_changes": changes,
        "service_period": inv.service_period,
        "totals": {
            "net": str(t.net),
            "vat": str(t.vat),
            "gross": str(t.gross),
            "deposit": str(deposit),
            "due": str(t.gross - deposit),
        },
        "reconciliation": {
            "baseline_net": str(sum((ln.total for ln in baseline), D(0))),
            "approved_deltas": str(sum((ln.total for ln in deltas), D(0))),
            "expected_net": str(expected),
            "invoice_net": str(t.net),
            "difference": str(difference),
            "reason": inv.deviation_reason,
            "passes": difference == 0 or bool(inv.deviation_reason),
        },
        "overrides": [
            {
                "line_id": o.line_id,
                "field": o.field,
                "original": o.original,
                "new": o.new,
                "user": display_name(session, o.user),
                "reason": o.reason,
                "at": o.at.isoformat(),
            }
            for o in overrides
        ],
        "company": settings(session)["company"],
        "payment_terms_days": ctx.policy.payment_terms_days,
    }


def edit_invoice(session: Session, inv: Invoice, op: dict[str, Any], user: str) -> None:
    lines = [line_from_dict(d) for d in inv.lines]
    reason = (op.get("reason") or "").strip() or None
    kind = op["op"]
    if kind == "set_reason":
        inv.deviation_reason = reason
        record_event(
            session, "invoice", inv.id, "deviation_reason", user=user, payload={"reason": reason}
        )
        session.flush()
        return
    idx = next((i for i, ln in enumerate(lines) if ln.line_id == op.get("line_id")), None)
    if idx is None:
        raise GuardError("Line not found")
    old = lines[idx]
    if not reason:
        raise GuardError("Invoice edits need a short reason")
    if kind == "set_price":
        new = Line(
            old.line_id,
            old.item_ref,
            old.description,
            old.qty,
            old.unit,
            old.unit_cost,
            cents(D(op["value"])),
            old.source,
            f"{old.calculation}; invoice edit by {user}",
        )
        field, before, after = "unit_price", str(old.unit_price), str(new.unit_price)
    elif kind == "set_qty":
        new = Line(
            old.line_id,
            old.item_ref,
            old.description,
            D(op["value"]),
            old.unit,
            old.unit_cost,
            old.unit_price,
            old.source,
            f"{old.calculation}; invoice edit by {user}",
        )
        field, before, after = "qty", str(old.qty), str(new.qty)
    else:
        raise GuardError(f"Unknown edit {kind}")
    lines[idx] = new
    session.add(
        PriceOverride(
            quote_id=inv.id,
            line_id=old.line_id,
            field=field,
            original=before,
            new=after,
            user=user,
            reason=reason,
        )
    )
    inv.lines = [line_to_dict(ln) for ln in lines]
    session.flush()


def require_reconciled(session: Session, inv: Invoice) -> None:
    """T30: a deviating invoice cannot be exported without a stated reason."""
    _, project, _ = load(session, inv.project_id)
    baseline = [ln for b in project.baseline for ln in b.lines]
    deltas = [ln for c in project.approved() for ln in c.lines]
    try:
        reconcile(baseline, deltas, [line_from_dict(d) for d in inv.lines], inv.deviation_reason)
    except ValueError as exc:
        raise GuardError(str(exc)) from exc


def invoice_csv(session: Session, inv: Invoice) -> str:
    require_reconciled(session, inv)
    buf = StringIO()
    w = csv.writer(buf)
    w.writerow(
        [
            "invoice_number",
            "line_id",
            "description",
            "qty",
            "unit",
            "unit_price_net",
            "total_net",
            "source",
        ]
    )
    for d in inv.lines:
        w.writerow(
            [
                inv.number,
                d["line_id"],
                d["description"],
                d["qty"],
                d["unit"],
                d["unit_price"],
                d["total"],
                (d.get("source") or {}).get("label", ""),
            ]
        )
    for nc in inv.no_charge:
        w.writerow(
            [
                inv.number,
                nc["change_id"],
                f"No charge: {nc['request']}",
                "1",
                "pc",
                "0.00",
                "0.00",
                f"included in position {nc['cites']}",
            ]
        )
    return buf.getvalue()
