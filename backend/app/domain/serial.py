"""Convert engine objects to JSON-safe dicts and back. Money stays as strings."""

from datetime import date
from typing import Any

from app.pricing.engine import PricedItem
from app.pricing.lines import Line, Source, SourceKind
from app.pricing.money import D


def source_to_dict(source: Source | None) -> dict[str, Any] | None:
    if source is None:
        return None
    return {
        "kind": source.kind.value,
        "ref": source.ref,
        "price_date": source.price_date.isoformat() if source.price_date else None,
        "template_ref": source.template_ref,
        "user": source.user,
        "reason": source.reason,
        "label": source.label(),
    }


def source_from_dict(data: dict[str, Any] | None) -> Source | None:
    if data is None:
        return None
    return Source(
        SourceKind(data["kind"]),
        data["ref"],
        date.fromisoformat(data["price_date"]) if data.get("price_date") else None,
        data.get("template_ref"),
        data.get("user"),
        data.get("reason"),
    )


def line_to_dict(line: Line) -> dict[str, Any]:
    return {
        "line_id": line.line_id,
        "item_ref": line.item_ref,
        "description": line.description,
        "qty": str(line.qty),
        "unit": line.unit,
        "unit_cost": str(line.unit_cost),
        "unit_price": str(line.unit_price),
        "total": str(line.total),
        "source": source_to_dict(line.source),
        "calculation": line.calculation,
        "optional": line.optional,
        "sourced": line.is_sourced,
    }


def line_from_dict(data: dict[str, Any]) -> Line:
    return Line(
        data["line_id"],
        data["item_ref"],
        data["description"],
        D(data["qty"]),
        data["unit"],
        D(data["unit_cost"]),
        D(data["unit_price"]),
        source_from_dict(data.get("source")),
        data.get("calculation", ""),
        bool(data.get("optional", False)),
    )


def item_to_dict(item: PricedItem) -> dict[str, Any]:
    r = item.request
    c = item.classification
    return {
        "item_ref": r.item_ref,
        "description": r.description,
        "template_id": r.template_id,
        "params": dict(r.params),
        "quantity": r.quantity,
        "confidence": str(r.confidence),
        "custom": r.custom,
        "item_class": c.item_class.value,
        "reasons": [x.value for x in c.reasons],
        "questions": list(c.questions),
        "detail": list(c.detail),
        "labour": [
            {
                "rate_id": lab.rate_id,
                "phase": lab.phase,
                "hours": str(lab.hours * r.quantity),
                "module": lab.module,
            }
            for lab in item.labour
        ],
    }
