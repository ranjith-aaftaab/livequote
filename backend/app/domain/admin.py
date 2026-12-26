"""Materials, labour and policy administration with history and impact preview."""

import csv
from decimal import Decimal, InvalidOperation
from io import StringIO
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    LabourRow,
    MaterialPriceChange,
    MaterialRow,
    Quote,
    SettingsHistory,
    SettingsRow,
    display_name,
)
from app.domain.quoting import GuardError
from app.domain.serial import line_from_dict
from app.domain.service import classify_items
from app.domain.state import build_ctx, material_to_row, materials, settings, today
from app.llm.schemas import ExtractedItem
from app.pricing.catalogue import MATERIAL_FIELDS, material_from_row, policy_from_dict
from app.pricing.engine import PricingContext
from app.pricing.money import D, cents
from app.pricing.quote import totals


def material_list(
    session: Session, q: str = "", category: str = "", stale: bool = False
) -> list[dict[str, Any]]:
    ctx = build_ctx(session)
    out = []
    for m in sorted(materials(session).values(), key=lambda x: x.material_id):
        age = m.age_days(today())
        if q and q.lower() not in f"{m.material_id} {m.name_en} {m.supplier}".lower():
            continue
        if category and m.category != category:
            continue
        if stale and age <= ctx.policy.price_freshness_days:
            continue
        out.append(
            {
                **material_to_row(m),
                "unit_cost": str(m.unit_cost),
                "age_days": age,
                "stale": age > ctx.policy.price_freshness_days,
            }
        )
    return out


def material_history(session: Session, material_id: str) -> list[dict[str, Any]]:
    rows = session.scalars(
        select(MaterialPriceChange)
        .where(MaterialPriceChange.material_id == material_id)
        .order_by(MaterialPriceChange.id)
    )
    return [
        {
            "old": r.old,
            "new": r.new,
            "source": r.source,
            "user": display_name(session, r.user),
            "at": r.at.isoformat(),
        }
        for r in rows
    ]


def set_material_price(
    session: Session, material_id: str, price: Decimal, source: str, user: str
) -> None:
    row = session.get(MaterialRow, material_id)
    if row is None:
        raise GuardError("Material not found")
    if price <= 0:
        raise GuardError("Price must be positive")
    if not source.strip():
        raise GuardError("Say where the new price comes from")
    old = row.data["price_net"]
    row.data = {
        **row.data,
        "price_net": str(cents(price)),
        "price_date": today().isoformat(),
        "price_source": source.strip(),
    }
    session.add(
        MaterialPriceChange(
            material_id=material_id,
            old=old,
            new=str(cents(price)),
            source=source.strip(),
            user=user,
        )
    )
    session.flush()


def bulk_change(
    session: Session, category: str, percent: Decimal, apply: bool, user: str
) -> list[dict[str, str]]:
    rows = [r for r in session.scalars(select(MaterialRow)) if r.data["category"] == category]
    if not rows:
        raise GuardError("No materials in this category")
    preview = []
    for r in rows:
        old = D(r.data["price_net"])
        new = cents(old * (1 + percent / 100))
        preview.append(
            {
                "material_id": r.material_id,
                "name": r.data["name_en"],
                "old": str(old),
                "new": str(new),
            }
        )
        if apply:
            set_material_price(
                session, r.material_id, new, f"bulk change {percent:+} % on {category}", user
            )
    return preview


def import_csv(session: Session, text: str, user: str) -> dict[str, int]:
    reader = csv.DictReader(StringIO(text))
    missing = set(MATERIAL_FIELDS) - set(reader.fieldnames or [])
    if missing:
        raise GuardError(f"CSV is missing columns: {', '.join(sorted(missing))}")
    created = updated = 0
    for raw in reader:
        try:
            m = material_from_row(raw)
        except (InvalidOperation, ValueError, KeyError) as exc:
            raise GuardError(f"Row {raw.get('material_id')}: {exc}") from exc
        row = session.get(MaterialRow, m.material_id)
        if row is None:
            session.add(MaterialRow(material_id=m.material_id, data=material_to_row(m)))
            created += 1
        else:
            if row.data["price_net"] != str(m.price_net):
                session.add(
                    MaterialPriceChange(
                        material_id=m.material_id,
                        old=row.data["price_net"],
                        new=str(m.price_net),
                        source=f"CSV import: {m.price_source}",
                        user=user,
                    )
                )
            row.data = material_to_row(m)
            updated += 1
    session.flush()
    return {"created": created, "updated": updated}


def labour_list(session: Session) -> list[dict[str, str]]:
    return [
        {"rate_id": r.rate_id, "role": r.role, "rate_per_hour_net": r.rate}
        for r in session.scalars(select(LabourRow).order_by(LabourRow.rate_id))
    ]


def _draft_impact(session: Session, ctx: PricingContext) -> list[dict[str, str]]:
    """What open drafts would cost if repriced now. Frozen versions are never touched."""
    from app.db.models import Enquiry

    out = []
    for q in session.scalars(select(Quote).where(Quote.status == "draft")):
        e = session.get(Enquiry, q.enquiry_id)
        if e is None or not e.extraction.get("raw_items"):
            continue
        current = totals([line_from_dict(d) for d in q.draft["lines"]], ctx.policy).net
        raw = [ExtractedItem.model_validate(i) for i in e.extraction["raw_items"]]
        repriced = [ln for p in classify_items(raw, ctx) for ln in p.lines]
        kept = [
            line_from_dict(d)
            for d in q.draft["lines"]
            if (d.get("source") or {}).get("kind") in ("manual", "policy")
        ]
        new = totals(repriced + kept, ctx.policy).net
        out.append(
            {
                "quote_id": q.id,
                "title": e.title,
                "current": str(current),
                "repriced": str(new),
                "difference": str(new - current),
            }
        )
    return out


def preview_settings(
    session: Session, changes: dict[str, Any], labour: dict[str, str]
) -> list[dict[str, str]]:
    ctx = build_ctx(session)
    data = {**settings(session), **changes}
    rates = dict(ctx.labour)
    from app.pricing.catalogue import LabourRate

    for rid, value in labour.items():
        if rid in rates:
            rates[rid] = LabourRate(rid, rates[rid].role, D(value))
    new_ctx = PricingContext(ctx.templates, ctx.catalogue, rates, policy_from_dict(data), ctx.today)
    return _draft_impact(session, new_ctx)


def save_settings(
    session: Session, changes: dict[str, Any], labour: dict[str, str], user: str
) -> None:
    row = session.get(SettingsRow, 1)
    if row is None:
        raise GuardError("Settings missing; reset the demo")
    data = {**row.data, **changes}
    policy_from_dict(data)
    row.data = data
    for rid, value in labour.items():
        lr = session.get(LabourRow, rid)
        if lr is None:
            raise GuardError(f"Unknown labour rate {rid}")
        if D(value) <= 0:
            raise GuardError("Rates must be positive")
        lr.rate = str(cents(D(value)))
    session.add(SettingsHistory(data={"settings": data, "labour": labour}, user=user))
    session.flush()
