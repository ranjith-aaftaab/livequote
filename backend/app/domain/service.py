"""Application service for enquiries and quotes. The API layer only calls these functions."""

import re
import secrets
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.capacity.planner import Job, can_take, phases_from_labour
from app.db.models import (
    Enquiry,
    Event,
    PriceOverride,
    Quote,
    QuoteVersion,
    display_name,
    record_event,
)
from app.domain import rule_extract
from app.domain.intake import TRANSCRIPT_PROMPT
from app.domain.llm_select import understand
from app.domain.quoting import (
    GuardError,
    approve_and_freeze,
    mark_sent,
    override_qty,
    override_unit_price,
)
from app.domain.screening_log import log_screening
from app.domain.serial import item_to_dict, line_from_dict, line_to_dict
from app.domain.state import build_ctx, settings, templates
from app.domain.transcripts import (
    Role,
    parse_transcript,
    render,
    resolve_changes_of_mind,
    speaker_labels,
    speakers,
)
from app.llm.evidence import check_evidence
from app.llm.schemas import EnquiryExtraction, ExtractedItem, TranscriptExtraction
from app.pricing.engine import (
    Classification,
    ItemRequest,
    PricedItem,
    PricingContext,
    classify,
    setup_line,
)
from app.pricing.lines import ItemClass, Line, Reason, Source, SourceKind
from app.pricing.money import D, cents
from app.pricing.quote import QuoteDraft, manual_line, totals
from app.pricing.reference import (
    allowance_amount,
    blended_rate,
    hidden_cost_suggestions,
    item_size,
    load_past_jobs,
    reference_class_allowance,
    rough_range,
)
from app.screening.rules import ScreeningInput, screen

ENQUIRY_PROMPT = (
    "Extract every item the customer asks for: template id if it matches a known template, "
    "parameters in mm as plain numbers, quantity, a confidence and a verbatim evidence phrase."
)
INJECTION = re.compile(r"ignore (all|previous|the)|discount|for free|kostenlos|rabatt", re.I)
CUSTOM_DESIGN_HOURS_PER_ITEM = D(4)


def now() -> datetime:
    return datetime.now(UTC)


def token() -> str:
    return secrets.token_urlsafe(16)


def _guard(session: Session, entity_id: str, kind: str, payload: dict[str, Any]) -> None:
    record_event(session, "guard", entity_id, kind, user="system", payload=payload)


# Enquiries ---------------------------------------------------------------------------------


def create_enquiry(session: Session, data: dict[str, Any]) -> Enquiry:
    count = session.scalar(select(func.count()).select_from(Enquiry)) or 0
    enquiry = Enquiry(
        id=f"E-{count + 1:03d}",
        title=data["title"],
        channel=data["channel"],
        text=data.get("text", ""),
        customer_name=data.get("customer_name", ""),
        postcode=data.get("postcode", ""),
        project_type=data.get("project_type", "retail"),
        requested_start=data.get("requested_start"),
        status="new",
    )
    session.add(enquiry)
    session.flush()
    return enquiry


def enquiry_view(e: Enquiry) -> dict[str, Any]:
    return {
        "id": e.id,
        "title": e.title,
        "channel": e.channel,
        "text": e.text,
        "customer_name": e.customer_name,
        "postcode": e.postcode,
        "project_type": e.project_type,
        "requested_start": e.requested_start,
        "status": e.status,
        "extraction": e.extraction,
        "screening": e.screening,
        "rough": e.rough,
        "created_at": e.created_at.isoformat(),
        "seconds_to_rough": _secs(e.created_at, e.rough_at),
        "seconds_to_precise": _secs(e.created_at, e.precise_at),
    }


def _secs(a: datetime, b: datetime | None) -> int | None:
    if b is None:
        return None
    a = a if a.tzinfo else a.replace(tzinfo=UTC)
    b = b if b.tzinfo else b.replace(tzinfo=UTC)
    return int((b - a).total_seconds())


def import_transcript(session: Session, e: Enquiry, raw: str, roles: dict[str, str]) -> None:
    """PARSE a meeting: pseudonymise, extract, verify evidence, resolve changes of mind."""
    ctx = build_ctx(session)
    segments = parse_transcript(raw)
    if not segments:
        raise GuardError("No speaker lines found. Upload a .vtt, .srt or timestamped .txt file.")
    role_map = {name: Role(roles.get(name, "Firm")) for name in speakers(segments)}
    rendered = render(segments, role_map)
    extraction, info = understand(
        TranscriptExtraction,
        TRANSCRIPT_PROMPT,
        rendered,
        [*speakers(segments), e.customer_name],
        lambda: TranscriptExtraction.model_validate(
            rule_extract.transcript_requirements(rendered, ctx.templates)
        ),
    )
    evidence = check_evidence(extraction.requirements, rendered)
    for bad in evidence.discarded:
        _guard(session, e.id, "evidence_quote_failed", {"quote": bad.quote, "key": bad.key})
    resolved = resolve_changes_of_mind(evidence.kept)
    groups: dict[str, list[ExtractedItem]] = {}
    for r in resolved:
        if r.requirement.item is not None:
            groups.setdefault(r.requirement.key, []).append(r.requirement.item)
    items = [rule_extract.merge_items(v) for v in groups.values()]
    e.text = rendered
    e.extraction = {
        "source": f"transcript ({info.source})",
        "note": info.note,
        "rendered": rendered,
        "speakers": speaker_labels(segments, role_map),
        "requirements": [
            {
                **r.requirement.model_dump(),
                "authoritative": r.authoritative,
                "customer_changed_mind": r.customer_changed_mind,
            }
            for r in resolved
        ],
        "discarded": [d.model_dump() for d in evidence.discarded],
        "budget_mentions": list(extraction.budget_mentions),
        "deadline_mentions": list(extraction.deadline_mentions),
        "raw_items": [i.model_dump() for i in items],
    }
    e.channel = "transcript"
    if info.redacted:
        _guard(session, e.id, "pii_redacted", {"count": info.redacted})
    session.flush()


def _raw_items(
    session: Session, e: Enquiry, ctx: PricingContext
) -> tuple[list[ExtractedItem], dict[str, Any]]:
    if e.extraction.get("raw_items"):
        return (
            [ExtractedItem.model_validate(i) for i in e.extraction["raw_items"]],
            {"source": e.extraction.get("source", "transcript"), "note": ""},
        )
    extraction, info = understand(
        EnquiryExtraction,
        ENQUIRY_PROMPT,
        e.text,
        [e.customer_name],
        lambda: rule_extract.extract_enquiry(e.text, ctx.templates),
    )
    if info.redacted:
        _guard(session, e.id, "pii_redacted", {"count": info.redacted})
    if info.schema_rejections:
        _guard(session, e.id, "schema_rejected", {"count": info.schema_rejections})
    if extraction.postcode and not e.postcode:
        e.postcode = extraction.postcode
    return list(extraction.items), {"source": info.source, "note": info.note}


def classify_items(raw: list[ExtractedItem], ctx: PricingContext) -> list[PricedItem]:
    return [
        classify(
            ItemRequest(
                str(n),
                it.description,
                it.template_id,
                it.params,
                D(str(it.confidence)),
                it.custom,
                it.quantity,
            ),
            ctx,
        )
        for n, it in enumerate(raw, start=1)
    ]


def extract_steps(session: Session, e: Enquiry) -> Iterator[dict[str, Any]]:
    """Understanding, then Classifying. Yields progress events for the SSE stream."""
    ctx = build_ctx(session)
    yield {"step": "understanding", "status": "running"}
    raw, meta = _raw_items(session, e, ctx)
    if INJECTION.search(e.text):
        _guard(session, e.id, "injection_ignored", {"text": INJECTION.search(e.text).group(0)})  # type: ignore[union-attr]
    yield {
        "step": "understanding",
        "status": "done",
        "source": meta["source"],
        "note": meta["note"],
        "items": len(raw),
    }
    yield {"step": "classifying", "status": "running"}
    priced = classify_items(raw, ctx)
    questions = [q for p in priced for q in p.classification.questions]
    for p in priced:
        for reason in p.classification.reasons:
            if reason in (Reason.MISSING_PARAMETER, Reason.MISSING_PRICE, Reason.STALE_PRICE):
                _guard(session, e.id, reason.value.lower(), {"item": p.request.description[:80]})
        yield {"step": "classifying", "status": "item", "item": item_to_dict(p)}
    e.extraction = {
        **e.extraction,
        "source": meta["source"],
        "note": meta["note"],
        "raw_items": [i.model_dump() for i in raw],
        "items": [item_to_dict(p) for p in priced],
        "questions": questions,
    }
    if e.status == "new":
        e.status = "screened"
    session.flush()
    greens = sum(1 for p in priced if p.classification.item_class is ItemClass.GREEN)
    yield {
        "step": "classifying",
        "status": "done",
        "green": greens,
        "yellow": len(priced) - greens,
        "questions": questions,
    }


def _size(e: Enquiry, ctx: PricingContext) -> tuple[Decimal, int]:
    total, missing = D(0), 0
    for it in e.extraction.get("raw_items", []):
        tid = it.get("template_id")
        size = item_size(ctx.templates[tid], it["params"], it["quantity"]) if tid else None
        if size is None:
            missing += 1
        else:
            total += size
    return total, missing


def rough_steps(session: Session, e: Enquiry) -> Iterator[dict[str, Any]]:
    ctx = build_ctx(session)
    yield {"step": "rough", "status": "running"}
    size, missing = _size(e, ctx)
    if size == 0:
        e.rough = {"available": False, "reason": "No item has enough dimensions for a range."}
    else:
        jobs = load_past_jobs()
        rr = rough_range(f"{e.project_type} {e.title} {e.text}", size, jobs, ctx.templates)
        e.rough = {
            "available": True,
            "p20": str(rr.p20),
            "median": str(rr.median),
            "p80": str(rr.p80),
            "size_m2": str(rr.size_m2.quantize(D("0.01"))),
            "neighbours": list(rr.neighbours),
            "items_without_size": missing,
            "source": "fictional seed history (15 jobs)",
        }
        e.rough_at = e.rough_at or now()
    session.flush()
    yield {"step": "rough", "status": "done", "rough": e.rough}


def screen_enquiry(session: Session, e: Enquiry) -> dict[str, Any]:
    ctx = build_ctx(session)
    items = e.extraction.get("items", [])
    classes = [ItemClass(i["item_class"]) for i in items]
    custom = sum(1 for i in items if {"NO_TEMPLATE", "CUSTOM_BUILD"} & set(i["reasons"]))
    estimate = D(e.rough["median"]) if e.rough.get("available") else D(0)
    missing = sum(1 for i in items if "MISSING_PARAMETER" in i["reasons"])
    requested = date.fromisoformat(e.requested_start) if e.requested_start else None
    earliest = None
    capacity: dict[str, Any] = {}
    labour = [lab for i in items for lab in i.get("labour", [])]
    if labour:
        from app.domain.insights import active_jobs, capacity_settings, week_to_date

        cap, factor, ceiling, method = capacity_settings(session)
        job = Job(e.id, e.title, phases_from_labour(labour))
        result = can_take(active_jobs(session), job, cap, factor, ceiling, method)
        if result.earliest_start_week is not None:
            earliest = week_to_date(result.earliest_start_week)
        capacity = {
            "earliest_start": earliest.isoformat() if earliest else None,
            "bottleneck": result.bottleneck,
        }
    result_s = screen(
        ScreeningInput(
            e.id,
            estimate,
            classes,
            custom * CUSTOM_DESIGN_HOURS_PER_ITEM,
            e.postcode or "90000",
            missing,
            earliest,
            requested,
        ),
        ctx.policy,
    )
    log_screening(session, e.id, result_s)
    e.screening = {
        "outcome": result_s.outcome.value,
        "rules": [{"rule_id": h.rule_id, "message": h.message} for h in result_s.fired],
        "conditions": list(result_s.conditions),
        "draft_message": result_s.draft_message,
        "estimate": str(estimate),
        "capacity": capacity,
        "decided": None,
    }
    session.flush()
    return e.screening


def decide_screening(session: Session, e: Enquiry, decision: str, user: str) -> None:
    if decision not in ("proceed", "decline"):
        raise GuardError("Decision must be proceed or decline")
    e.screening = {**e.screening, "decided": decision}
    if decision == "decline":
        e.status = "declined"
    record_event(session, "enquiry", e.id, f"screening_{decision}", user=user)
    session.flush()


# Quotes ------------------------------------------------------------------------------------


def _suggestions(ctx: PricingContext, e: Enquiry, net: Decimal) -> list[dict[str, Any]]:
    jobs = load_past_jobs()
    rate = blended_rate([r.rate_per_hour_net for r in ctx.labour.values()])
    out = []
    for text in hidden_cost_suggestions(jobs, rate, has_setup_line=False):
        out.append(
            {
                "key": "workshop_setup",
                "title": "Workshop setup",
                "detail": text.split(": ", 1)[1] + ". Policy POL-SETUP-1 prices it once.",
                "lines": [line_to_dict(ln) for ln in setup_line(ctx)],
            }
        )
    allowance = reference_class_allowance(e.project_type, jobs, rate)
    amount = allowance_amount(net, allowance)
    if amount > 0:
        line = Line(
            "R.1",
            "R",
            f"Risk allowance ({e.project_type} reference class)",
            D(1),
            "lump sum",
            amount,
            amount,
            Source(SourceKind.POLICY, f"REF-CLASS-{allowance.project_type}"),
            f"net {net} x median overrun {allowance.median_overrun} of "
            f"{allowance.sample_size} past {allowance.project_type} jobs = {amount}",
            optional=True,
        )
        out.append(
            {
                "key": "risk_allowance",
                "title": "Risk allowance",
                "detail": f"Median overrun {allowance.median_overrun:.1%}, P80 "
                f"{allowance.p80_overrun:.1%} over {allowance.sample_size} "
                f"similar past jobs (Flyvbjerg reference class).",
                "lines": [line_to_dict(line)],
            }
        )
    return out


def price_steps(session: Session, e: Enquiry) -> Iterator[dict[str, Any]]:
    """Pricing: every line from code, streamed one by one, then a draft quote is stored."""
    ctx = build_ctx(session)
    raw = [ExtractedItem.model_validate(i) for i in e.extraction.get("raw_items", [])]
    if not raw:
        raise GuardError("Run extraction first.")
    priced = classify_items(raw, ctx)
    yield {"step": "pricing", "status": "running"}
    lines: list[Line] = []
    for p in priced:
        for ln in p.lines:
            lines.append(ln)
            yield {"step": "pricing", "status": "line", "line": line_to_dict(ln)}
    net = totals(lines, ctx.policy).net
    existing = session.scalar(
        select(Quote).where(Quote.enquiry_id == e.id, Quote.status == "draft")
    )
    quote = existing or Quote(id=f"Q-{e.id[2:]}", enquiry_id=e.id, public_token=token())
    quote.draft = {
        "items": [item_to_dict(p) for p in priced],
        "lines": [line_to_dict(ln) for ln in lines],
        "resolved": {},
        "suggestions": _suggestions(ctx, e, net),
        "added": [],
        "dismissed": [],
    }
    if existing is None:
        session.add(quote)
    session.flush()
    sources = {ln.source.ref for ln in lines if ln.source}
    yield {
        "step": "pricing",
        "status": "done",
        "quote_id": quote.id,
        "summary": f"{len(lines)} lines priced from {len(sources)} price sources. "
        f"{sum(1 for p in priced if p.classification.item_class is ItemClass.YELLOW)}"
        f" items open.",
    }


SPECIAL_POSITIONS = {"S": "Workshop setup", "R": "Risk allowance"}


def position_title(item: dict[str, Any] | None, ref: str) -> str:
    """Customer-facing position name: quantity and template name, never the raw transcript."""
    if item is None:
        return SPECIAL_POSITIONS.get(ref, "Additional position")
    tid = item.get("template_id")
    name = templates()[tid].name if tid in templates() else "Custom item"
    qty = int(item.get("quantity", 1))
    return f"{qty} × {name}" if qty > 1 else name  # noqa: RUF001 - typographic times sign


def draft_of(quote: Quote) -> QuoteDraft:
    items = [
        PricedItem(
            ItemRequest(
                i["item_ref"],
                i["description"],
                i["template_id"],
                i["params"],
                D(i["confidence"]),
                i["custom"],
                i["quantity"],
            ),
            Classification(ItemClass(i["item_class"]), tuple(Reason(r) for r in i["reasons"])),
        )
        for i in quote.draft["items"]
    ]
    return QuoteDraft(
        items,
        [line_from_dict(ln) for ln in quote.draft["lines"]],
        {k: v["user"] for k, v in quote.draft.get("resolved", {}).items()},
    )


def _store(quote: Quote, draft: QuoteDraft, **extra: Any) -> None:
    quote.draft = {**quote.draft, "lines": [line_to_dict(ln) for ln in draft.lines], **extra}


def _template_of(quote: Quote, line_id: str) -> str:
    ref = line_id.split(".", maxsplit=1)[0]
    return next((i["template_id"] or "" for i in quote.draft["items"] if i["item_ref"] == ref), "")


_EditHandler = Callable[[Session, Quote, QuoteDraft, dict[str, Any], str, PricingContext], bool]


def _edit_price(
    session: Session,
    quote: Quote,
    draft: QuoteDraft,
    op: dict[str, Any],
    user: str,
    ctx: PricingContext,
) -> bool:
    override_unit_price(
        session,
        quote.id,
        draft,
        line_id=op["line_id"],
        new_price=D(op["value"]),
        user=user,
        reason=_reason(op),
        policy=ctx.policy,
        template_id=_template_of(quote, op["line_id"]),
    )
    return True


def _edit_qty(
    session: Session,
    quote: Quote,
    draft: QuoteDraft,
    op: dict[str, Any],
    user: str,
    _ctx: PricingContext,
) -> bool:
    override_qty(
        session,
        quote.id,
        draft,
        line_id=op["line_id"],
        new_qty=D(op["value"]),
        user=user,
        reason=_reason(op),
        template_id=_template_of(quote, op["line_id"]),
    )
    return True


def _edit_remove(
    session: Session,
    quote: Quote,
    draft: QuoteDraft,
    op: dict[str, Any],
    user: str,
    _ctx: PricingContext,
) -> bool:
    old = next((ln for ln in draft.lines if ln.line_id == op["line_id"]), None)
    if old is None:
        raise GuardError("Line not found")
    if not _reason(op):
        raise GuardError("Removing a line needs a short reason")
    session.add(
        PriceOverride(
            quote_id=quote.id,
            line_id=old.line_id,
            field="removed",
            template_id=_template_of(quote, old.line_id),
            original=str(old.total),
            new="0",
            user=user,
            reason=_reason(op),
        )
    )
    draft.lines = [ln for ln in draft.lines if ln.line_id != old.line_id]
    return True


def _edit_add(
    session: Session,
    quote: Quote,
    draft: QuoteDraft,
    op: dict[str, Any],
    user: str,
    ctx: PricingContext,
) -> bool:
    item_ref = op.get("item_ref") or f"M{len(draft.lines) + 1}"
    n = 1 + sum(1 for ln in draft.lines if ln.item_ref == item_ref)
    if op["op"] == "add_manual":
        line = manual_line(
            f"{item_ref}.m{n}",
            item_ref,
            description=op["description"],
            qty=D(op["qty"]),
            unit=op["unit"],
            unit_price=D(op["unit_price"]),
            user=user,
            reason=_reason(op) or "",
            policy=ctx.policy,
            at=now(),
        )
    else:
        m = ctx.catalogue.get(op["material_id"])
        if m is None:
            raise GuardError("Material not in the catalogue")
        price = cents(m.unit_cost * ctx.policy.markup)
        line = Line(
            f"{item_ref}.c{n}",
            item_ref,
            m.name_en,
            D(op["qty"]),
            m.unit,
            m.unit_cost,
            price,
            Source(SourceKind.CATALOGUE, m.material_id, m.price_date),
            f"{m.price_net} / {m.pack_size} = {m.unit_cost} per {m.unit}; x "
            f"{ctx.policy.markup} markup = {price}; chosen by {user}",
        )
    session.add(
        PriceOverride(
            quote_id=quote.id,
            line_id=line.line_id,
            field="added",
            original="",
            new=str(line.total),
            user=user,
            reason=_reason(op),
        )
    )
    draft.lines.append(line)
    return True


def _edit_resolve(
    session: Session,
    quote: Quote,
    draft: QuoteDraft,
    op: dict[str, Any],
    user: str,
    _ctx: PricingContext,
) -> bool:
    lines = [ln for ln in draft.lines if ln.item_ref == op["item_ref"]]
    if not lines:
        raise GuardError("Add at least one line for this item before resolving it")
    if any(not ln.is_sourced for ln in lines):
        raise GuardError("Remove or replace the lines without a source first")
    if not _reason(op):
        raise GuardError("Resolving a yellow item needs a short note")
    resolved = {
        **quote.draft.get("resolved", {}),
        op["item_ref"]: {"user": user, "reason": _reason(op), "at": now().isoformat()},
    }
    session.add(
        PriceOverride(
            quote_id=quote.id,
            line_id=op["item_ref"],
            field="resolved",
            original="YELLOW",
            new="resolved",
            user=user,
            reason=_reason(op),
        )
    )
    _store(quote, draft, resolved=resolved)
    return False


def _edit_suggestion(
    session: Session,
    quote: Quote,
    draft: QuoteDraft,
    op: dict[str, Any],
    user: str,
    _ctx: PricingContext,
) -> bool:
    sug = next((s for s in quote.draft.get("suggestions", []) if s["key"] == op["key"]), None)
    if sug is None:
        raise GuardError("Suggestion not found")
    field = "added" if op["op"] == "add_suggestion" else "dismissed"
    if field == "added" and op["key"] not in quote.draft.get("added", []):
        draft.lines += [line_from_dict(ln) for ln in sug["lines"]]
    record_event(
        session, "quote", quote.id, f"suggestion_{field}", user=user, payload={"key": op["key"]}
    )
    _store(quote, draft, **{field: [*quote.draft.get(field, []), op["key"]]})
    return False


def _edit_reprice(
    session: Session,
    quote: Quote,
    draft: QuoteDraft,
    _op: dict[str, Any],
    user: str,
    ctx: PricingContext,
) -> bool:
    priced = classify_items([ExtractedItem.model_validate(i) for i in _raw(quote, session)], ctx)
    keep = [
        ln
        for ln in draft.lines
        if ln.source and ln.source.kind in (SourceKind.MANUAL, SourceKind.POLICY)
    ]
    draft.lines = [ln for p in priced for ln in p.lines] + keep
    record_event(session, "quote", quote.id, "repriced", user=user)
    quote.draft = {**quote.draft, "items": [item_to_dict(p) for p in priced]}
    return True


_EDITS: dict[str, _EditHandler] = {
    "set_price": _edit_price,
    "set_qty": _edit_qty,
    "remove_line": _edit_remove,
    "add_manual": _edit_add,
    "add_catalogue": _edit_add,
    "resolve_item": _edit_resolve,
    "add_suggestion": _edit_suggestion,
    "dismiss_suggestion": _edit_suggestion,
    "reprice": _edit_reprice,
}


def _reason(op: dict[str, Any]) -> str | None:
    return (op.get("reason") or "").strip() or None


def edit_quote(session: Session, quote: Quote, op: dict[str, Any], user: str) -> None:
    """Every edit is audited in price_overrides. Frozen versions are never touched."""
    if quote.status != "draft":
        raise GuardError("This quote is frozen. Changes go through the site journal.")
    handler = _EDITS.get(op.get("op", ""))
    if handler is None:
        raise GuardError(f"Unknown edit {op.get('op')}")
    draft = draft_of(quote)
    if handler(session, quote, draft, op, user, build_ctx(session)):
        _store(quote, draft)
    session.flush()


def _raw(quote: Quote, session: Session) -> list[dict[str, Any]]:
    e = session.get(Enquiry, quote.enquiry_id)
    return list(e.extraction.get("raw_items", [])) if e else []


def quote_view(session: Session, quote: Quote) -> dict[str, Any]:
    ctx = build_ctx(session)
    draft = draft_of(quote)
    t = totals(draft.lines, ctx.policy)
    versions = session.scalars(
        select(QuoteVersion).where(QuoteVersion.quote_id == quote.id).order_by(QuoteVersion.version)
    ).all()
    overrides = session.scalars(
        select(PriceOverride).where(PriceOverride.quote_id == quote.id).order_by(PriceOverride.id)
    ).all()
    events = session.scalars(
        select(Event).where(Event.entity == "quote", Event.entity_id == quote.id).order_by(Event.id)
    ).all()
    e = session.get(Enquiry, quote.enquiry_id)
    open_items = draft.open_items()
    approved_followups = {
        ev.payload.get("draft_event")
        for ev in session.scalars(
            select(Event).where(Event.entity_id == quote.id, Event.kind == "followup_approved")
        )
    }
    followups = [
        {
            "id": ev.id,
            "label": ev.payload.get("label"),
            "due": ev.payload.get("due"),
            "text": ev.payload.get("text"),
            "approved": ev.id in approved_followups,
        }
        for ev in session.scalars(
            select(Event).where(Event.entity_id == quote.id, Event.kind == "followup_drafted")
        )
    ]
    return {
        "id": quote.id,
        "enquiry_id": quote.enquiry_id,
        "status": quote.status,
        "title": e.title if e else "",
        "customer_name": e.customer_name if e else "",
        "public_token": quote.public_token if quote.status in ("sent", "accepted") else None,
        "items": quote.draft["items"],
        "lines": quote.draft["lines"],
        "resolved": quote.draft.get("resolved", {}),
        "suggestions": [
            s
            for s in quote.draft.get("suggestions", [])
            if s["key"] not in quote.draft.get("added", [])
            and s["key"] not in quote.draft.get("dismissed", [])
        ],
        "open_items": open_items,
        "blockers": draft.blockers(),
        "sendable": draft.sendable,
        "totals": {
            "net": str(t.net),
            "vat": str(t.vat),
            "gross": str(t.gross),
            "margin_pct": str(t.margin_pct),
            "below_margin_warning": t.below_margin_warning,
            "vat_rate": str(ctx.policy.vat_rate),
        },
        "versions": [
            {
                "version": v.version,
                "net": v.net,
                "frozen_by": display_name(session, v.frozen_by),
                "note": v.note,
                "at": v.at.isoformat(),
            }
            for v in versions
        ],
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
        "events": [
            {
                "kind": ev.kind,
                "user": ev.user,
                "user_id": ev.user_id,
                "role": ev.role,
                "payload": ev.payload,
                "at": ev.at.isoformat(),
            }
            for ev in events
        ],
        "followups": followups,
        "seconds_to_precise": _secs(e.created_at, e.precise_at) if e else None,
        "override_reason_threshold": str(ctx.policy.override_reason_threshold),
        "deposit_percent": str(ctx.policy.deposit_percent),
        "validity_days": ctx.policy.quote_validity_days,
    }


def approve_quote(session: Session, quote: Quote, user: str) -> QuoteVersion:
    ctx = build_ctx(session)
    try:
        version = approve_and_freeze(session, quote, draft_of(quote), user, ctx.policy)
    except GuardError as exc:
        _guard(session, quote.id, "send_blocked_open_items", {"message": str(exc)})
        raise
    e = session.get(Enquiry, quote.enquiry_id)
    if e is not None and e.precise_at is None:
        e.precise_at = now()
    session.flush()
    return version


def send_quote(session: Session, quote: Quote, user: str) -> None:
    mark_sent(session, quote, user)
    e = session.get(Enquiry, quote.enquiry_id)
    if e is not None:
        e.status = "quote_sent"
    validity = int(settings(session)["quote_validity_days"])
    sent = now().date()
    for label, due in (
        ("Day 2 reminder", sent + timedelta(days=2)),
        ("Day 5 reminder", sent + timedelta(days=5)),
        ("Two days before expiry", sent + timedelta(days=validity - 2)),
    ):
        record_event(
            session,
            "followup",
            quote.id,
            "followup_drafted",
            user="system",
            payload={
                "label": label,
                "due": due.isoformat(),
                "approved": False,
                "text": f"Hello, a short follow-up on our quotation {quote.id}. "
                "We are happy to answer questions or adjust details.",
            },
        )
    session.flush()


def approve_followup(session: Session, event_id: int, user: str) -> None:
    ev = session.get(Event, event_id)
    if ev is None or ev.kind != "followup_drafted":
        raise GuardError("Follow-up not found")
    record_event(
        session,
        "followup",
        ev.entity_id,
        "followup_approved",
        user=user,
        payload={"draft_event": event_id, "label": ev.payload.get("label")},
    )
    session.flush()


def latest_version(session: Session, quote_id: str) -> QuoteVersion | None:
    return session.scalars(
        select(QuoteVersion)
        .where(QuoteVersion.quote_id == quote_id)
        .order_by(QuoteVersion.version.desc())
    ).first()


def public_quote(session: Session, tok: str, record_view: bool = True) -> dict[str, Any]:
    quote = session.scalar(select(Quote).where(Quote.public_token == tok))
    if quote is None or quote.status not in ("sent", "accepted"):
        raise GuardError("This quotation link is not valid.")
    if record_view:
        record_event(
            session,
            "quote",
            quote.id,
            "customer_viewed",
            user="customer",
            payload={"variant": quote.variant},
        )
    v = latest_version(session, quote.id)
    ctx = build_ctx(session)
    lines = [line_from_dict(d) for d in (v.lines if v else [])]
    t = totals(lines, ctx.policy)
    e = session.get(Enquiry, quote.enquiry_id)
    sent = next(
        (
            ev.at
            for ev in session.scalars(
                select(Event).where(Event.entity_id == quote.id, Event.kind == "sent")
            )
        ),
        now(),
    )
    valid_until = (sent + timedelta(days=ctx.policy.quote_validity_days)).date()
    company = settings(session)["company"]
    groups: dict[str, list[dict[str, Any]]] = {}
    for d in v.lines if v else []:
        groups.setdefault(d["item_ref"], []).append(
            {k: d[k] for k in ("line_id", "description", "qty", "unit", "unit_price", "total")}
        )
    names = {i["item_ref"]: i for i in quote.draft["items"]}
    return {
        "quote_id": quote.id,
        "status": quote.status,
        "title": e.title if e else "",
        "company": company["name"],
        "version": v.version if v else None,
        "positions": [
            {
                "ref": ref,
                "title": position_title(names.get(ref), ref),
                "total": str(sum((D(x["total"]) for x in ls), D(0))),
                "lines": ls,
            }
            for ref, ls in groups.items()
        ],
        "net": str(t.net),
        "vat": str(t.vat),
        "gross": str(t.gross),
        "valid_until": valid_until.isoformat(),
        "deposit": str(cents(t.gross * ctx.policy.deposit_percent)),
        "terms": "Changes are quoted and confirmed in writing before work starts.",
    }


def accept_quote(session: Session, tok: str, name: str, agreed: bool) -> str:
    from app.domain.projects import create_project

    if not agreed or not name.strip():
        raise GuardError("Please enter your name and confirm the terms.")
    quote = session.scalar(select(Quote).where(Quote.public_token == tok))
    if quote is None or quote.status != "sent":
        raise GuardError("This quotation cannot be accepted any more.")
    v = latest_version(session, quote.id)
    if v is None:
        raise GuardError("No frozen version exists.")
    record_event(
        session,
        "quote",
        quote.id,
        "customer_accepted",
        user=f"customer:{name}",
        payload={"version": v.version, "variant": quote.variant},
    )
    quote.status = "accepted"
    e = session.get(Enquiry, quote.enquiry_id)
    if e is not None:
        e.status = "accepted"
    project = create_project(session, quote, v)
    session.flush()
    return project.id
