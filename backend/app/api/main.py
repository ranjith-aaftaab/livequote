"""FastAPI application. Thin: validates input, calls services, maps guard errors to 422."""

import json
import logging
from collections.abc import Callable, Iterator
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from typing import Annotated, Any, TypeVar

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.api import admin_routes, auth_routes
from app.api.deps import DB, get_engine
from app.auth.deps import (
    Manager,
    Owner,
    Supervisor,
    require_manager,
    require_owner,
    require_supervisor,
    require_viewer,
)
from app.auth.service import ensure_demo_users, ensure_setup_token
from app.config import get_settings
from app.db.models import (
    ChangeRow,
    Enquiry,
    Invoice,
    MaterialRow,
    ProjectRow,
    Quote,
    session_scope,
)
from app.domain import admin, insights, projects, service
from app.domain.demo import reset_demo
from app.domain.quoting import GuardError
from app.domain.serial import item_to_dict, line_from_dict, line_to_dict
from app.domain.state import build_ctx, materials_csv, settings, templates, today
from app.llm.client import LLMError
from app.ops.logging import configure_logging, configure_sentry
from app.pdf.documents import invoice_pdf, quote_pdf, requirements_pdf
from app.pricing.engine import ItemRequest, classify
from app.pricing.money import D
from app.pricing.quote import totals
from app.security.http import SecurityMiddleware
from app.security.links import check_public
from app.security.uploads import UploadRejectedError, check_upload
from app.stt.whisper import STTError, transcribe

T = TypeVar("T")
SETTINGS = get_settings()  # raises ConfigError with every problem listed (section 3.5)
configure_logging(SETTINGS.log_level)
configure_sentry(SETTINGS.sentry_dsn, SETTINGS.app_env)
log = logging.getLogger("livequote")


def _startup_data() -> Engine:
    engine = get_engine()
    with session_scope(engine) as s:
        if SETTINGS.is_demo:
            empty = (s.scalar(select(func.count()).select_from(MaterialRow)) or 0) == 0
            if empty:
                reset_demo(engine)
            if SETTINGS.demo_password:
                ensure_demo_users(s, SETTINGS.demo_password)
        ensure_setup_token(s)
    return engine


ENGINE = _startup_data()
DOCS = not SETTINGS.is_production
app = FastAPI(
    title="LiveQuote API",
    version="3.0.0-dev",
    description="Quoting, change control and capacity planning for ShopfitCo.",
    docs_url="/docs" if DOCS else None,
    redoc_url=None,
    openapi_url="/openapi.json" if DOCS else None,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=SETTINGS.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "X-CSRF-Token", "X-Request-Id"],
)
app.add_middleware(
    SecurityMiddleware,
    max_json=SETTINGS.max_json_bytes,
    max_upload=SETTINGS.max_upload_bytes,
    hsts=SETTINGS.is_production,
)
app.include_router(auth_routes.router)
app.include_router(admin_routes.router)


@app.exception_handler(GuardError)
async def guard_error(_r: Request, exc: GuardError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": str(exc)})


@app.exception_handler(LLMError)
async def llm_error(_r: Request, exc: LLMError) -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": str(exc), "retry": True})


@app.exception_handler(STTError)
async def stt_error(_r: Request, exc: STTError) -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": str(exc)})


@app.exception_handler(InvalidOperation)
async def bad_number(_r: Request, _exc: InvalidOperation) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": "Please enter a valid number."})


@app.exception_handler(ValueError)
async def bad_value(_r: Request, exc: ValueError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": str(exc)})


def _get(session: Session, model: type[T], key: str, label: str) -> T:
    obj = session.get(model, key)
    if obj is None:
        raise HTTPException(404, f"{label} {key} not found")
    return obj


@app.exception_handler(UploadRejectedError)
async def upload_rejected(_r: Request, exc: UploadRejectedError) -> JSONResponse:
    return JSONResponse(status_code=415, content={"detail": str(exc)})


@app.exception_handler(Exception)
async def unexpected(request: Request, exc: Exception) -> JSONResponse:
    rid = getattr(request.state, "request_id", "")
    log.exception("unhandled error", extra={"request_id": rid}, exc_info=exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "Something went wrong on our side. Reference: " + rid},
    )


def _sse(work: Callable[[Session], Iterator[dict[str, Any]]]) -> StreamingResponse:
    def stream() -> Iterator[str]:
        try:
            with session_scope(ENGINE) as session:
                for event in work(session):
                    yield f"data: {json.dumps(event)}\n\n"
        except (GuardError, LLMError) as exc:
            yield f"data: {json.dumps({'step': 'error', 'detail': str(exc)})}\n\n"
        yield 'data: {"step": "end"}\n\n'

    return StreamingResponse(stream(), media_type="text/event-stream")


# System ------------------------------------------------------------------------------------


@app.get("/health")
def health() -> dict[str, bool]:
    """Public liveness only. Details are at /admin/health for owners (section 3.4)."""
    return {"ok": True}


@app.post("/demo/reset", dependencies=[Depends(require_owner)])
def demo_reset() -> dict[str, bool]:
    if not SETTINGS.is_demo:
        raise HTTPException(404, "Not Found")
    reset_demo(ENGINE)
    return {"ok": True}


# Enquiries ---------------------------------------------------------------------------------


class EnquiryIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    channel: str = Field(pattern="^(voice|text|transcript|photo)$")
    text: str = ""
    customer_name: str = ""
    postcode: str = ""
    project_type: str = "retail"
    requested_start: str | None = None


class TranscriptIn(BaseModel):
    raw: str = Field(min_length=1)
    roles: dict[str, str] = {}


class Decision(BaseModel):
    decision: str


@app.get("/enquiries", dependencies=[Depends(require_viewer)])
def list_enquiries(session: DB) -> list[dict[str, Any]]:
    rows = session.scalars(select(Enquiry).order_by(Enquiry.id.desc())).all()
    quotes = {q.enquiry_id: q.id for q in session.scalars(select(Quote))}
    return [
        {
            "id": e.id,
            "title": e.title,
            "customer_name": e.customer_name,
            "status": e.status,
            "channel": e.channel,
            "screening": e.screening.get("outcome"),
            "quote_id": quotes.get(e.id),
            "created_at": e.created_at.isoformat(),
        }
        for e in rows
    ]


@app.post("/enquiries", dependencies=[Depends(require_manager)])
def create_enquiry(body: EnquiryIn, session: DB) -> dict[str, Any]:
    return service.enquiry_view(service.create_enquiry(session, body.model_dump()))


@app.get("/enquiries/{eid}", dependencies=[Depends(require_viewer)])
def get_enquiry(eid: str, session: DB) -> dict[str, Any]:
    e = _get(session, Enquiry, eid, "Enquiry")
    quote = session.scalar(select(Quote).where(Quote.enquiry_id == eid))
    return {**service.enquiry_view(e), "quote_id": quote.id if quote else None}


@app.post("/enquiries/{eid}/transcribe", dependencies=[Depends(require_supervisor)])
async def transcribe_audio(
    eid: str,
    session: DB,
    audio: Annotated[UploadFile | None, File()] = None,
    fixture: Annotated[str | None, Form()] = None,
) -> dict[str, str]:
    e = _get(session, Enquiry, eid, "Enquiry")
    data = b""
    if audio is not None:
        raw = await audio.read()
        data = check_upload("audio", audio.filename or "", audio.content_type or "", raw).data
    text, source = transcribe(data, fixture)
    e.text = (e.text + "\n" + text).strip() if e.text else text
    e.extraction = {}
    return {"text": text, "source": source}


@app.post("/enquiries/{eid}/transcript", dependencies=[Depends(require_manager)])
def import_transcript(eid: str, body: TranscriptIn, session: DB) -> dict[str, Any]:
    e = _get(session, Enquiry, eid, "Enquiry")
    service.import_transcript(session, e, body.raw, body.roles)
    return service.enquiry_view(e)


@app.post("/enquiries/{eid}/speakers", dependencies=[Depends(require_manager)])
def transcript_speakers(eid: str, body: TranscriptIn) -> dict[str, Any]:
    from app.domain.transcripts import parse_transcript, speakers

    segments = parse_transcript(body.raw)
    return {"enquiry_id": eid, "speakers": speakers(segments), "segments": len(segments)}


@app.get("/enquiries/{eid}/extract", dependencies=[Depends(require_manager)])
def extract(eid: str) -> StreamingResponse:
    def work(session: Session) -> Iterator[dict[str, Any]]:
        yield from service.extract_steps(session, _get(session, Enquiry, eid, "Enquiry"))

    return _sse(work)


@app.get("/enquiries/{eid}/rough", dependencies=[Depends(require_manager)])
def rough(eid: str) -> StreamingResponse:
    def work(session: Session) -> Iterator[dict[str, Any]]:
        yield from service.rough_steps(session, _get(session, Enquiry, eid, "Enquiry"))

    return _sse(work)


@app.post("/enquiries/{eid}/price", dependencies=[Depends(require_manager)])
def price(eid: str) -> StreamingResponse:
    def work(session: Session) -> Iterator[dict[str, Any]]:
        yield from service.price_steps(session, _get(session, Enquiry, eid, "Enquiry"))

    return _sse(work)


@app.post("/enquiries/{eid}/screen", dependencies=[Depends(require_manager)])
def screen(eid: str, session: DB) -> dict[str, Any]:
    return service.screen_enquiry(session, _get(session, Enquiry, eid, "Enquiry"))


@app.post("/enquiries/{eid}/screening-decision")
def screening_decision(actor: Manager, eid: str, body: Decision, session: DB) -> dict[str, Any]:
    e = _get(session, Enquiry, eid, "Enquiry")
    service.decide_screening(session, e, body.decision, actor.id)
    return service.enquiry_view(e)


@app.get("/enquiries/{eid}/requirements.pdf", dependencies=[Depends(require_viewer)])
def requirements(eid: str, session: DB) -> Response:
    e = _get(session, Enquiry, eid, "Enquiry")
    if not e.extraction.get("requirements"):
        raise GuardError("No meeting transcript imported for this enquiry.")
    return Response(requirements_pdf(e.title, e.extraction, today()), media_type="application/pdf")


# Quotes ------------------------------------------------------------------------------------


class QuoteEdit(BaseModel):
    op: str
    line_id: str | None = None
    item_ref: str | None = None
    value: str | None = None
    reason: str | None = None
    description: str | None = None
    qty: str | None = None
    unit: str | None = None
    unit_price: str | None = None
    material_id: str | None = None
    key: str | None = None


@app.get("/quotes", dependencies=[Depends(require_viewer)])
def list_quotes(session: DB) -> list[dict[str, Any]]:
    ctx = build_ctx(session)
    out = []
    for q in session.scalars(select(Quote).order_by(Quote.id.desc())):
        e = session.get(Enquiry, q.enquiry_id)
        net = totals([line_from_dict(d) for d in q.draft["lines"]], ctx.policy).net
        out.append(
            {
                "id": q.id,
                "title": e.title if e else "",
                "status": q.status,
                "net": str(net),
                "open_items": len(service.draft_of(q).open_items()),
            }
        )
    return out


@app.get("/quotes/{qid}", dependencies=[Depends(require_viewer)])
def get_quote(qid: str, session: DB) -> dict[str, Any]:
    return service.quote_view(session, _get(session, Quote, qid, "Quote"))


@app.patch("/quotes/{qid}")
def patch_quote(actor: Manager, qid: str, body: QuoteEdit, session: DB) -> dict[str, Any]:
    q = _get(session, Quote, qid, "Quote")
    service.edit_quote(session, q, body.model_dump(exclude_none=True), actor.id)
    return service.quote_view(session, q)


@app.post("/quotes/{qid}/lines")
def add_line(actor: Manager, qid: str, body: QuoteEdit, session: DB) -> dict[str, Any]:
    if body.op not in ("add_manual", "add_catalogue"):
        raise GuardError("Use op add_manual or add_catalogue")
    return patch_quote(actor, qid, body, session)


@app.post("/quotes/{qid}/approve")
def approve(actor: Owner, qid: str, session: DB) -> dict[str, Any]:
    q = _get(session, Quote, qid, "Quote")
    service.approve_quote(session, q, actor.id)
    return service.quote_view(session, q)


@app.post("/quotes/{qid}/send")
def send(actor: Owner, qid: str, session: DB) -> dict[str, Any]:
    q = _get(session, Quote, qid, "Quote")
    service.send_quote(session, q, actor.id)
    return service.quote_view(session, q)


@app.post("/followups/{event_id}/approve")
def approve_followup(actor: Owner, event_id: int, session: DB) -> dict[str, bool]:
    service.approve_followup(session, event_id, actor.id)
    return {"ok": True}


@app.get("/quotes/{qid}/pdf", dependencies=[Depends(require_viewer)])
def quote_pdf_route(qid: str, session: DB) -> Response:
    q = _get(session, Quote, qid, "Quote")
    view = service.quote_view(session, q)
    version = service.latest_version(session, qid)
    draft = version is None
    if version is not None:
        view["lines"] = version.lines
        ctx = build_ctx(session)
        t = totals([line_from_dict(d) for d in version.lines], ctx.policy)
        view["totals"] = {
            **view["totals"],
            "net": str(t.net),
            "vat": str(t.vat),
            "gross": str(t.gross),
        }
        view["version"] = version.version
    issued = today()
    pdf = quote_pdf(
        view,
        settings(session)["company"],
        issued,
        issued + timedelta(days=int(view["validity_days"])),
        draft,
    )
    return Response(
        pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{qid}.pdf"'},
    )


class AcceptIn(BaseModel):
    name: str
    agree: bool


@app.get("/public/quote/{tok}")
def public_quote(tok: str, request: Request, session: DB) -> dict[str, Any]:
    check_public(session, request, "quote", tok, "viewed")
    return service.public_quote(session, tok)


@app.post("/public/quote/{tok}/accept")
def accept(tok: str, body: AcceptIn, request: Request, session: DB) -> dict[str, str]:
    check_public(session, request, "quote", tok, "accept")
    return {"project_id": service.accept_quote(session, tok, body.name, body.agree)}


# Projects and changes ----------------------------------------------------------------------


class JournalIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    audio_ref: str | None = None


class ChangePrice(BaseModel):
    description: str
    qty: str
    unit: str
    unit_price: str
    reason: str
    credit: bool = False


class NameIn(BaseModel):
    name: str


class QuestionIn(BaseModel):
    question: str


@app.get("/projects", dependencies=[Depends(require_viewer)])
def list_projects(session: DB) -> list[dict[str, Any]]:
    return [
        {
            "id": p.id,
            "name": p.name,
            **{
                k: projects.project_view(session, p.id)[k]
                for k in ("baseline_net", "current_net", "change_pct", "in_revision_review")
            },
        }
        for p in session.scalars(select(ProjectRow).order_by(ProjectRow.id))
    ]


@app.get("/projects/{pid}", dependencies=[Depends(require_viewer)])
def get_project(pid: str, session: DB) -> dict[str, Any]:
    return projects.project_view(session, pid)


@app.post("/projects/{pid}/journal")
def journal(actor: Supervisor, pid: str, body: JournalIn, session: DB) -> dict[str, Any]:
    projects.add_journal(session, pid, body.text, actor.id, body.audio_ref)
    return projects.project_view(session, pid)


@app.get("/projects/{pid}/changes", dependencies=[Depends(require_viewer)])
def changes(pid: str, session: DB) -> list[dict[str, Any]]:
    changes_list: list[dict[str, Any]] = projects.project_view(session, pid)["changes"]
    return changes_list


@app.patch("/changes/{cid}")
def price_change(actor: Manager, cid: str, body: ChangePrice, session: DB) -> dict[str, Any]:
    projects.price_change_manually(session, cid, body.model_dump(), actor.id)
    return projects.project_view(session, _get(session, ChangeRow, cid, "Change").project_id)


@app.post("/changes/{cid}/approve-internal")
def approve_internal(actor: Manager, cid: str, session: DB) -> dict[str, Any]:
    projects.approve_internal(session, cid, actor.id)
    return projects.project_view(session, _get(session, ChangeRow, cid, "Change").project_id)


@app.post("/projects/{pid}/revision-review/acknowledge")
def acknowledge(actor: Manager, pid: str, session: DB) -> dict[str, Any]:
    projects.acknowledge_review(session, pid, actor.id)
    return projects.project_view(session, pid)


@app.get("/public/change/{tok}")
def public_change(tok: str, request: Request, session: DB) -> dict[str, Any]:
    check_public(session, request, "change", tok, "viewed")
    return projects.public_change(session, tok)


@app.post("/public/change/{tok}/approve")
def client_approve(tok: str, body: NameIn, request: Request, session: DB) -> dict[str, bool]:
    check_public(session, request, "change", tok, "approve")
    projects.approve_by_client(session, tok, body.name)
    return {"ok": True}


@app.post("/public/change/{tok}/question")
def client_question(tok: str, body: QuestionIn, request: Request, session: DB) -> dict[str, bool]:
    check_public(session, request, "change", tok, "question")
    projects.ask_question(session, tok, body.question)
    return {"ok": True}


# Invoices ----------------------------------------------------------------------------------


class InvoiceIn(BaseModel):
    deduct_deposit: bool = True


@app.post("/projects/{pid}/invoice")
def create_invoice(actor: Owner, pid: str, body: InvoiceIn, session: DB) -> dict[str, Any]:
    inv = projects.create_invoice(session, pid, body.deduct_deposit, actor.id)
    return projects.invoice_view(session, inv)


@app.get("/invoices", dependencies=[Depends(require_manager)])
def list_invoices(session: DB) -> list[dict[str, Any]]:
    return [
        {
            "id": i.id,
            "number": i.number,
            "project_id": i.project_id,
            "created_at": i.created_at.isoformat(),
        }
        for i in session.scalars(select(Invoice).order_by(Invoice.id.desc()))
    ]


@app.get("/invoices/{iid}", dependencies=[Depends(require_manager)])
def get_invoice(iid: str, session: DB) -> dict[str, Any]:
    return projects.invoice_view(session, _get(session, Invoice, iid, "Invoice"))


@app.patch("/invoices/{iid}")
def patch_invoice(actor: Owner, iid: str, body: QuoteEdit, session: DB) -> dict[str, Any]:
    inv = _get(session, Invoice, iid, "Invoice")
    projects.edit_invoice(session, inv, body.model_dump(exclude_none=True), actor.id)
    return projects.invoice_view(session, inv)


@app.get("/invoices/{iid}/pdf", dependencies=[Depends(require_manager)])
def invoice_pdf_route(iid: str, session: DB) -> Response:
    inv = _get(session, Invoice, iid, "Invoice")
    projects.require_reconciled(session, inv)
    view = projects.invoice_view(session, inv)
    row = _get(session, ProjectRow, inv.project_id, "Project")
    quote = _get(session, Quote, row.quote_id, "Quote")
    e = session.get(Enquiry, quote.enquiry_id)
    return Response(
        invoice_pdf(view, e.customer_name if e else "Customer", today()),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{inv.number}.pdf"'},
    )


@app.get("/invoices/{iid}/csv", dependencies=[Depends(require_manager)])
def invoice_csv(iid: str, session: DB) -> Response:
    inv = _get(session, Invoice, iid, "Invoice")
    return Response(
        projects.invoice_csv(session, inv),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{inv.number}.csv"'},
    )


# Admin -------------------------------------------------------------------------------------


class PriceIn(BaseModel):
    price_net: str
    source: str


class BulkIn(BaseModel):
    category: str
    percent: str
    apply: bool = False


class CsvIn(BaseModel):
    csv: str


class SettingsIn(BaseModel):
    settings: dict[str, Any] = {}
    labour: dict[str, str] = {}


class CalcIn(BaseModel):
    params: dict[str, str]
    quantity: int = Field(default=1, ge=1, le=500)


@app.get("/materials", dependencies=[Depends(require_viewer)])
def get_materials(
    session: DB, q: str = "", category: str = "", stale: bool = False
) -> list[dict[str, Any]]:
    return admin.material_list(session, q, category, stale)


@app.patch("/materials/{mid}")
def patch_material(actor: Owner, mid: str, body: PriceIn, session: DB) -> dict[str, Any]:
    admin.set_material_price(session, mid, D(body.price_net), body.source, actor.id)
    return next(m for m in admin.material_list(session, mid) if m["material_id"] == mid)


@app.get("/materials/{mid}/history", dependencies=[Depends(require_viewer)])
def material_history(mid: str, session: DB) -> list[dict[str, Any]]:
    return admin.material_history(session, mid)


@app.post("/materials/bulk")
def bulk(actor: Owner, body: BulkIn, session: DB) -> list[dict[str, str]]:
    return admin.bulk_change(session, body.category, D(body.percent), body.apply, actor.id)


@app.post("/materials/import")
def import_materials(actor: Owner, body: CsvIn, session: DB) -> dict[str, int]:
    return admin.import_csv(session, body.csv, actor.id)


@app.get("/materials-export.csv", dependencies=[Depends(require_viewer)])
def export_materials(session: DB) -> Response:
    return Response(
        materials_csv(session),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="materials.csv"'},
    )


@app.get("/labour-rates", dependencies=[Depends(require_viewer)])
def labour_rates(session: DB) -> list[dict[str, str]]:
    return admin.labour_list(session)


@app.get("/settings", dependencies=[Depends(require_manager)])
def get_firm_settings(session: DB) -> dict[str, Any]:
    return settings(session)


@app.post("/settings/preview", dependencies=[Depends(require_manager)])
def preview(body: SettingsIn, session: DB) -> list[dict[str, str]]:
    return admin.preview_settings(session, body.settings, body.labour)


@app.patch("/settings")
def patch_settings(actor: Owner, body: SettingsIn, session: DB) -> dict[str, Any]:
    admin.save_settings(session, body.settings, body.labour, actor.id)
    return settings(session)


@app.patch("/labour-rates")
def patch_labour(actor: Owner, body: SettingsIn, session: DB) -> list[dict[str, str]]:
    admin.save_settings(session, {}, body.labour, actor.id)
    return admin.labour_list(session)


@app.get("/templates", dependencies=[Depends(require_viewer)])
def list_templates() -> list[dict[str, Any]]:
    return [
        {
            "template_id": t.template_id,
            "name": t.name,
            "formula_version": t.formula_version,
            "synonyms": list(t.synonyms),
            "manual_confirmation": t.manual_confirmation,
            "required": {k: v.model_dump(mode="json") for k, v in t.required.items()},
            "optional": {k: v.model_dump(mode="json") for k, v in t.optional.items()},
            "modules": t.modules,
        }
        for t in templates().values()
    ]


@app.post("/templates/{tid}/calculate", dependencies=[Depends(require_manager)])
def calculate(tid: str, body: CalcIn, session: DB) -> dict[str, Any]:
    ctx = build_ctx(session)
    if tid not in ctx.templates:
        raise HTTPException(404, f"Template {tid} not found")
    priced = classify(ItemRequest("1", tid, tid, body.params, D(1), quantity=body.quantity), ctx)
    t = totals(priced.lines, ctx.policy)
    return {
        "item": item_to_dict(priced),
        "bom": [
            {
                "label": b.label,
                "material_id": b.material_id,
                "qty_net": str(b.qty_net),
                "waste_pct": str(b.waste_pct),
                "qty": str(b.qty),
                "unit": b.unit,
                "module": b.module,
            }
            for b in priced.bom
        ],
        "lines": [line_to_dict(ln) for ln in priced.lines],
        "totals": {
            "net": str(t.net),
            "vat": str(t.vat),
            "gross": str(t.gross),
            "margin_pct": str(t.margin_pct),
        },
    }


# Planning and insight ----------------------------------------------------------------------


class CanTakeIn(BaseModel):
    enquiry_id: str


class SimulateIn(BaseModel):
    overrides: dict[str, str] = {}


class BenchmarkIn(BaseModel):
    label: str
    manual_minutes: str
    livequote_minutes: str
    deviation_pct: str = "0"
    corrections: int = 0


@app.get("/capacity", dependencies=[Depends(require_viewer)])
def capacity(session: DB) -> dict[str, Any]:
    return insights.capacity_view(session)


@app.post("/capacity/can-take", dependencies=[Depends(require_manager)])
def can_take(body: CanTakeIn, session: DB) -> dict[str, Any]:
    e = _get(session, Enquiry, body.enquiry_id, "Enquiry")
    labour = [lab for i in e.extraction.get("items", []) for lab in i.get("labour", [])]
    if not labour:
        raise GuardError("Classify the enquiry first: no priced labour yet.")
    return insights.can_take_view(session, labour, e.title)


@app.get("/home", dependencies=[Depends(require_viewer)])
def home(session: DB) -> dict[str, Any]:
    return insights.home_view(session)


@app.get("/impact", dependencies=[Depends(require_viewer)])
def impact(session: DB) -> dict[str, Any]:
    return insights.impact_view(session)


@app.post("/impact/simulate", dependencies=[Depends(require_manager)])
def simulate(body: SimulateIn, session: DB) -> dict[str, Any]:
    for key, value in body.overrides.items():
        try:
            Decimal(value)
        except InvalidOperation as exc:
            raise GuardError(f"{key} must be a number") from exc
    return insights.impact_view(session, body.overrides)


@app.post("/benchmark")
def add_benchmark(actor: Manager, body: BenchmarkIn, session: DB) -> list[dict[str, Any]]:
    insights.add_benchmark(session, body.model_dump(), actor.id)
    return insights.benchmark_list(session)


@app.get("/benchmark", dependencies=[Depends(require_viewer)])
def get_benchmark(session: DB) -> list[dict[str, Any]]:
    return insights.benchmark_list(session)


@app.get("/proof", dependencies=[Depends(require_viewer)])
def proof(session: DB) -> dict[str, Any]:
    return insights.proof_view(session)
