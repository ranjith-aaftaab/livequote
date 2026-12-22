"""classify, price and assemble items. Deterministic; imports nothing from app.llm."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.pricing.bom import BomLine, LabourLine, build_bom, build_labour, check_params
from app.pricing.catalogue import LabourRate, Material, Policy
from app.pricing.lines import ItemClass, Line, Reason, Source, SourceKind
from app.pricing.money import D, cents, unit4
from app.pricing.templates import Template


@dataclass(frozen=True)
class ItemRequest:
    """An item as extracted from an enquiry. Parameters are raw strings; no money."""

    item_ref: str
    description: str
    template_id: str | None
    params: Mapping[str, str]
    confidence: Decimal
    custom: bool = False
    quantity: int = 1


@dataclass(frozen=True)
class Classification:
    item_class: ItemClass
    reasons: tuple[Reason, ...]
    questions: tuple[str, ...] = ()
    detail: tuple[str, ...] = ()


@dataclass(frozen=True)
class PricedItem:
    request: ItemRequest
    classification: Classification
    bom: tuple[BomLine, ...] = ()
    labour: tuple[LabourLine, ...] = ()
    lines: tuple[Line, ...] = ()


@dataclass(frozen=True)
class PricingContext:
    templates: Mapping[str, Template]
    catalogue: Mapping[str, Material]
    labour: Mapping[str, LabourRate]
    policy: Policy
    today: date


def _question(template: Template, name: str, invalid: bool) -> str:
    spec = template.required.get(name) or template.optional[name]
    human = name.replace("_", " ")
    if spec.choices:
        options = ", ".join(c.replace("_", " ") for c in spec.choices)
        return f"Which {human} would you like for the {template.name.lower()}? Options: {options}."
    unit = f" in {spec.unit}" if spec.unit else ""
    lead = "Could you confirm" if invalid else "What is"
    return f"{lead} the {human}{unit} of the {template.name.lower()}?"


def classify(item: ItemRequest, ctx: PricingContext) -> PricedItem:
    """GREEN only if template, confidence, parameters, fresh prices and labour rates all exist."""
    reasons: list[Reason] = []
    detail: list[str] = []
    template = ctx.templates.get(item.template_id) if item.template_id else None
    if template is None:
        cls = Classification(
            ItemClass.YELLOW, (Reason.NO_TEMPLATE,), detail=("no parametric template matches",)
        )
        return PricedItem(item, cls)
    if item.confidence < ctx.policy.confidence_threshold:
        reasons.append(Reason.LOW_CONFIDENCE)
        detail.append(
            f"template match confidence {item.confidence} below {ctx.policy.confidence_threshold}"
        )
    if item.custom:
        reasons.append(Reason.CUSTOM_BUILD)
    if template.manual_confirmation:
        reasons.append(Reason.CUSTOM_BUILD)
        detail.append(template.manual_confirmation)
    check = check_params(template, item.params)
    if check.missing or check.invalid:
        reasons.append(Reason.MISSING_PARAMETER)
        questions = [_question(template, n, invalid=False) for n in check.missing]
        questions += [_question(template, n, invalid=True) for n in check.invalid]
        detail.append("missing or invalid: " + ", ".join((*check.missing, *check.invalid)))
        cls = Classification(
            ItemClass.YELLOW, tuple(dict.fromkeys(reasons)), tuple(questions), tuple(detail)
        )
        return PricedItem(item, cls)
    bom = build_bom(template, check.resolved, ctx.catalogue, ctx.policy)
    labour = build_labour(template, check.resolved)
    for line in bom:
        material = ctx.catalogue.get(line.material_id) if line.material_id else None
        if material is None:
            reasons.append(Reason.MISSING_PRICE)
            detail.append(f"{line.label}: no catalogue material for this combination")
        elif material.age_days(ctx.today) > ctx.policy.price_freshness_days:
            reasons.append(Reason.STALE_PRICE)
            detail.append(
                f"{material.material_id} price is {material.age_days(ctx.today)} days old"
            )
    for lab in labour:
        if lab.rate_id not in ctx.labour:
            reasons.append(Reason.MISSING_PRICE)
            detail.append(f"labour rate {lab.rate_id} not found")
    lines = tuple(_price(item, template, bom, labour, ctx))
    unique = tuple(dict.fromkeys(reasons))
    cls = Classification(ItemClass.YELLOW if unique else ItemClass.GREEN, unique, (), tuple(detail))
    return PricedItem(item, cls, tuple(bom), tuple(labour), lines)


def _price(
    item: ItemRequest,
    template: Template,
    bom: list[BomLine],
    labour: list[LabourLine],
    ctx: PricingContext,
) -> list[Line]:
    markup = ctx.policy.markup
    n_units = D(item.quantity)
    per = f" x {item.quantity} units" if item.quantity != 1 else ""
    out: list[Line] = []
    for n, b in enumerate(bom, start=1):
        material = ctx.catalogue.get(b.material_id) if b.material_id else None
        lid = f"{item.item_ref}.{n}"
        if material is None:
            out.append(
                Line(
                    lid,
                    item.item_ref,
                    b.label,
                    b.qty * n_units,
                    b.unit,
                    unit4(D(0)),
                    cents(D(0)),
                    None,
                    "no source: price missing",
                )
            )
            continue
        unit_price = cents(material.unit_cost * markup)
        calc = (
            f"{b.qty_net} {b.unit} x (1 + {b.waste_pct} waste) = {b.qty} {b.unit}; "
            f"{material.price_net} / {material.pack_size} = {material.unit_cost} per {b.unit}; "
            f"x {markup} markup = {unit_price}{per}"
        )
        src = Source(
            SourceKind.CATALOGUE, material.material_id, material.price_date, template.source_ref
        )
        out.append(
            Line(
                lid,
                item.item_ref,
                f"{b.label}: {material.name_en}",
                b.qty * n_units,
                b.unit,
                material.unit_cost,
                unit_price,
                src,
                calc,
            )
        )
    for m, lab in enumerate(labour, start=len(bom) + 1):
        rate = ctx.labour.get(lab.rate_id)
        lid = f"{item.item_ref}.{m}"
        if rate is None:
            out.append(
                Line(
                    lid,
                    item.item_ref,
                    lab.label,
                    lab.hours * n_units,
                    "h",
                    unit4(D(0)),
                    cents(D(0)),
                    None,
                    "no source: labour rate missing",
                )
            )
            continue
        unit_price = cents(rate.rate_per_hour_net * markup)
        calc = (
            f"{lab.minutes} min / 60 = {lab.hours} h; {rate.rate_per_hour_net} per h "
            f"x {markup} markup = {unit_price}{per}"
        )
        src = Source(SourceKind.LABOUR, rate.rate_id, template_ref=template.source_ref)
        out.append(
            Line(
                lid,
                item.item_ref,
                f"Labour: {lab.label}",
                lab.hours * n_units,
                "h",
                unit4(rate.rate_per_hour_net),
                unit_price,
                src,
                calc,
            )
        )
    return out


def setup_line(ctx: PricingContext, ref: str = "S") -> list[Line]:
    """Workshop setup once per project, sourced from the setup policy (addresses the leak)."""
    p = ctx.policy
    rate = ctx.labour[p.setup_rate_id]
    machine = ctx.labour["LR-MACHINE"]
    cost = unit4(
        p.setup_hours * rate.rate_per_hour_net + p.setup_machine_hours * machine.rate_per_hour_net
    )
    price = cents(cost * p.markup)
    calc = (
        f"{p.setup_hours} h x {rate.rate_per_hour_net} + {p.setup_machine_hours} h x "
        f"{machine.rate_per_hour_net} = {cost}; x {p.markup} markup = {price}"
    )
    return [
        Line(
            f"{ref}.1",
            ref,
            "Workshop setup (machines, jigs, material handling)",
            D(1),
            "lump sum",
            cost,
            price,
            Source(SourceKind.POLICY, p.setup_policy_id),
            calc,
        )
    ]
