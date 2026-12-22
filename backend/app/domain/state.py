"""Pricing context from the database, settings, and the demo reset."""

import csv
import json
from dataclasses import asdict
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Enquiry, LabourRow, MaterialRow, SettingsRow
from app.paths import SEED_DIR
from app.pricing.catalogue import (
    LabourRate,
    Material,
    load_labour,
    load_materials,
    load_settings,
    material_from_row,
    policy_from_dict,
)
from app.pricing.engine import PricingContext
from app.pricing.templates import Template, load_templates

_TEMPLATES: dict[str, Template] = {}


def templates() -> dict[str, Template]:
    if not _TEMPLATES:
        _TEMPLATES.update(load_templates())
    return _TEMPLATES


def material_to_row(m: Material) -> dict[str, Any]:
    data = asdict(m)
    data["pack_size"] = str(m.pack_size)
    data["price_net"] = str(m.price_net)
    data["price_date"] = m.price_date.isoformat()
    return data


def materials(session: Session) -> dict[str, Material]:
    rows = session.scalars(select(MaterialRow)).all()
    return {r.material_id: material_from_row({k: str(v) for k, v in r.data.items()}) for r in rows}


def labour(session: Session) -> dict[str, LabourRate]:
    return {
        r.rate_id: LabourRate(r.rate_id, r.role, Decimal(r.rate))
        for r in session.scalars(select(LabourRow)).all()
    }


def settings(session: Session) -> dict[str, Any]:
    row = session.get(SettingsRow, 1)
    return dict(row.data) if row else load_settings()


def today() -> date:
    return datetime.now(UTC).date()


def build_ctx(session: Session) -> PricingContext:
    return PricingContext(
        templates(),
        materials(session),
        labour(session),
        policy_from_dict(settings(session)),
        today(),
    )


def seed_reference_data(session: Session) -> None:
    for m in load_materials().values():
        session.add(MaterialRow(material_id=m.material_id, data=material_to_row(m)))
    for r in load_labour().values():
        session.add(LabourRow(rate_id=r.rate_id, role=r.role, rate=str(r.rate_per_hour_net)))
    session.add(SettingsRow(id=1, data=load_settings()))
    session.flush()


def seed_enquiries(session: Session) -> list[Enquiry]:
    data = json.loads((SEED_DIR / "enquiries.json").read_text(encoding="utf-8"))
    out = []
    for e in data["enquiries"]:
        enquiry = Enquiry(
            id=e["id"],
            title=e["title"],
            channel=e["channel"],
            text=e["text"],
            customer_name=e["customer_name"],
            postcode=e["postcode"],
            project_type=e["project_type"],
            requested_start=e["requested_start"],
            status=e["status"],
        )
        session.add(enquiry)
        out.append(enquiry)
    session.flush()
    return out


def materials_csv(session: Session) -> str:
    from io import StringIO

    from app.pricing.catalogue import MATERIAL_FIELDS

    buf = StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(MATERIAL_FIELDS))
    writer.writeheader()
    for m in sorted(materials(session).values(), key=lambda x: x.material_id):
        row = material_to_row(m)
        row["verified"] = str(m.verified).lower()
        writer.writerow({k: row[k] for k in MATERIAL_FIELDS})
    return buf.getvalue()
