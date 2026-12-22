"""Turn a template plus parameters into material and labour quantities. No prices here."""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from app.pricing.catalogue import Material, Policy
from app.pricing.expr import evaluate
from app.pricing.money import D, ceil_int, cents, qty3
from app.pricing.templates import Rule, Template


@dataclass(frozen=True)
class ParamCheck:
    resolved: dict[str, str]
    missing: tuple[str, ...]
    invalid: tuple[str, ...]


@dataclass(frozen=True)
class BomLine:
    rule_id: str
    label: str
    material_id: str | None
    qty_net: Decimal
    unit: str
    waste_pct: Decimal
    qty: Decimal
    module: str | None


@dataclass(frozen=True)
class LabourLine:
    rule_id: str
    label: str
    rate_id: str
    minutes: Decimal
    hours: Decimal
    phase: str
    module: str | None


def _as_decimal(value: str) -> Decimal | None:
    try:
        return D(value.strip())
    except InvalidOperation:
        return None


def check_params(template: Template, params: Mapping[str, str]) -> ParamCheck:
    resolved: dict[str, str] = {}
    missing: list[str] = []
    invalid: list[str] = []
    for name in template.required:
        value = str(params.get(name, "")).strip()
        if not value:
            missing.append(name)
            continue
        resolved[name] = value
    for name, spec in template.optional.items():
        value = str(params.get(name, "")).strip()
        resolved[name] = value or (spec.default or "")
    for name, value in resolved.items():
        spec = template.required.get(name) or template.optional[name]
        if spec.choices is not None and value not in spec.choices:
            invalid.append(name)
        elif spec.choices is None and spec.unit is not None:
            number = _as_decimal(value)
            if (
                number is None
                or (spec.min is not None and number < spec.min)
                or (spec.max is not None and number > spec.max)
            ):
                invalid.append(name)
    return ParamCheck(resolved, tuple(missing), tuple(invalid))


def numeric_names(resolved: Mapping[str, str]) -> dict[str, Decimal]:
    names: dict[str, Decimal] = {}
    for key, value in resolved.items():
        number = _as_decimal(value)
        if number is not None:
            names[key] = number
    return names


def applies(rule: Rule, resolved: Mapping[str, str], names: Mapping[str, Decimal]) -> bool:
    if rule.when and any(resolved.get(k) != v for k, v in rule.when.items()):
        return False
    if rule.unless and all(resolved.get(k) == v for k, v in rule.unless.items()):
        return False
    return not (rule.when_positive and names.get(rule.when_positive, D(0)) <= 0)


def resolve_material(template: Template, rule: Rule, resolved: Mapping[str, str]) -> str | None:
    if rule.material:
        return rule.material
    if rule.slot is None:
        return None
    slot = template.material_slots[rule.slot]
    return slot.map.get("|".join(resolved.get(k, "") for k in slot.key))


def build_bom(
    template: Template,
    resolved: Mapping[str, str],
    catalogue: Mapping[str, Material],
    policy: Policy,
) -> list[BomLine]:
    names = numeric_names(resolved)
    lines: list[BomLine] = []
    for rule in template.bom:
        if not applies(rule, resolved, names) or rule.qty is None or rule.unit is None:
            continue
        qty_net = qty3(evaluate(rule.qty, names))
        if qty_net <= 0:
            continue
        material_id = resolve_material(template, rule, resolved)
        material = catalogue.get(material_id) if material_id else None
        waste = policy.waste_by_class.get(material.waste_class, D(0)) if material else D(0)
        qty = qty3(qty_net * (1 + waste))
        if rule.unit == "pc":
            qty = ceil_int(qty)
        lines.append(
            BomLine(rule.id, rule.label, material_id, qty_net, rule.unit, waste, qty, rule.module)
        )
    return lines


def build_labour(template: Template, resolved: Mapping[str, str]) -> list[LabourLine]:
    names = numeric_names(resolved)
    lines: list[LabourLine] = []
    for rule in template.labour:
        if not applies(rule, resolved, names) or rule.minutes is None or rule.role is None:
            continue
        minutes = qty3(evaluate(rule.minutes, names))
        if minutes <= 0:
            continue
        lines.append(
            LabourLine(
                rule.id,
                rule.label,
                rule.role,
                minutes,
                cents(minutes / 60),
                rule.phase or "workshop",
                rule.module,
            )
        )
    return lines
