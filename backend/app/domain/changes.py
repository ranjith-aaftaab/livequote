"""Site changes: scope check against the frozen quote, the change gate and revision review.

Scope decisions are deterministic. The LLM only supplies a ChangeIntent (action, target words,
item parameters); this module decides NEW, INCLUDED, CREDIT or UNCLEAR and prices the delta.
"""

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from decimal import Decimal
from enum import StrEnum

from app.domain.quoting import GuardError
from app.llm.schemas import ChangeAction, ChangeIntent
from app.pricing.engine import ItemRequest, PricingContext, classify
from app.pricing.lines import ItemClass, Line, Reason, Source, SourceKind
from app.pricing.money import D, cents
from app.pricing.templates import match_template


class Scope(StrEnum):
    NEW = "NEW"
    INCLUDED = "INCLUDED"
    CREDIT = "CREDIT"
    UNCLEAR = "UNCLEAR"


class Gate(StrEnum):
    BLOCKED = "BLOCKED"
    INTERNAL_APPROVED = "INTERNAL_APPROVED"
    CLIENT_APPROVED = "CLIENT_APPROVED"


class Lane(StrEnum):
    GREEN = "GREEN"
    YELLOW = "YELLOW"
    INCLUDED = "INCLUDED"
    CREDIT = "CREDIT"
    UNCLEAR = "UNCLEAR"
    APPROVED = "APPROVED"


@dataclass(frozen=True)
class FrozenItem:
    """One item of the accepted quote: position number, how it was built, its frozen lines."""

    position: str
    description: str
    template_id: str
    params: Mapping[str, str]
    quantity: int
    lines: tuple[Line, ...]

    @property
    def net(self) -> Decimal:
        return sum((ln.total for ln in self.lines), D(0))


@dataclass
class ChangeItem:
    change_id: str
    intent: ChangeIntent
    scope: Scope
    item_class: ItemClass | None
    reasons: tuple[Reason, ...]
    lines: list[Line]
    cites: str | None = None
    question: str | None = None
    gate: Gate = Gate.BLOCKED
    resolved_by: str | None = None

    @property
    def delta(self) -> Decimal:
        return sum((ln.total for ln in self.lines), D(0))

    @property
    def lane(self) -> Lane:
        if self.gate is Gate.CLIENT_APPROVED:
            return Lane.APPROVED
        if self.scope is Scope.INCLUDED:
            return Lane.INCLUDED
        if self.scope is Scope.UNCLEAR:
            return Lane.UNCLEAR
        if self.item_class is ItemClass.YELLOW and not self.resolved_by:
            return Lane.YELLOW
        return Lane.CREDIT if self.scope is Scope.CREDIT else Lane.GREEN

    @property
    def work_allowed(self) -> bool:
        """Guardrail 11: no work on a change before the client has approved it."""
        return self.gate is Gate.CLIENT_APPROVED or self.scope is Scope.INCLUDED


_ORDINALS = {"first": 0, "second": 1, "third": 2, "fourth": 3, "last": -1}


def find_target(
    hint: str | None, baseline: Sequence[FrozenItem], ctx: PricingContext
) -> FrozenItem | None:
    if not hint:
        return None
    position = re.search(r"\b(\d+\.\d+)\b", hint)
    if position:
        hits = [b for b in baseline if b.position == position.group(1)]
        return hits[0] if hits else None
    template_id = match_template(hint, dict(ctx.templates))
    candidates = [b for b in baseline if b.template_id == template_id]
    ordinal = next((v for k, v in _ORDINALS.items() if k in hint.lower().split()), None)
    if ordinal is not None and len(candidates) > 1:
        return candidates[ordinal] if -len(candidates) <= ordinal < len(candidates) else None
    return candidates[0] if len(candidates) == 1 else None


def _negate(lines: Sequence[Line], prefix: str, per_unit: int) -> list[Line]:
    return [
        replace(
            ln,
            line_id=f"{prefix}.{n}",
            item_ref=prefix,
            qty=-(ln.qty / per_unit),
            source=Source(SourceKind.CHANGE, f"credit of {ln.line_id}"),
            calculation=f"credit: -{ln.qty / per_unit} x {ln.unit_price} "
            f"(frozen line {ln.line_id})",
        )
        for n, ln in enumerate(lines, start=1)
    ]


def _material_param(target: FrozenItem, new_material: str, ctx: PricingContext) -> str | None:
    template = ctx.templates[target.template_id]
    for name, spec in {**template.required, **template.optional}.items():
        if spec.choices and new_material in spec.choices and "material" in name:
            return name
    return None


def _frozen_rate_copy(target: FrozenItem, prefix: str, units: int) -> list[Line]:
    per = D(target.quantity)
    return [
        replace(
            ln,
            line_id=f"{prefix}.{n}",
            item_ref=prefix,
            qty=ln.qty / per * units,
            source=Source(SourceKind.CHANGE, f"accepted rate of {ln.line_id}"),
            calculation=f"{ln.qty / per * units} x {ln.unit_price} at accepted rate "
            f"(frozen line {ln.line_id})",
        )
        for n, ln in enumerate(target.lines, start=1)
    ]


def _net_out(new: Sequence[Line], old: Sequence[Line], prefix: str) -> list[Line]:
    """Price difference only: lines identical in description, quantity and price cancel out."""
    remaining = list(old)
    delta: list[Line] = []
    for ln in new:
        twin = next(
            (
                o
                for o in remaining
                if o.description == ln.description
                and o.unit_price == ln.unit_price
                and o.qty == ln.qty
            ),
            None,
        )
        if twin is not None:
            remaining.remove(twin)
        else:
            delta.append(ln)
    delta += _negate(remaining, f"{prefix}x", 1)
    return [
        replace(ln, line_id=f"{prefix}.{n}", item_ref=prefix) for n, ln in enumerate(delta, start=1)
    ]


def _unclear(change_id: str, intent: ChangeIntent, question: str) -> ChangeItem:
    return ChangeItem(change_id, intent, Scope.UNCLEAR, None, (), [], question=question)


def _move(
    cid: str, intent: ChangeIntent, target: FrozenItem | None, _ctx: PricingContext
) -> ChangeItem:
    if target and any("install" in ln.description.lower() for ln in target.lines):
        return ChangeItem(cid, intent, Scope.INCLUDED, None, (), [], cites=target.position)
    return _unclear(
        cid, intent, f"Which item should be moved? No match for '{intent.target_hint}'."
    )


def _remove(
    cid: str, intent: ChangeIntent, target: FrozenItem | None, _ctx: PricingContext
) -> ChangeItem:
    if target is None:
        return _unclear(
            cid, intent, f"Which item should be removed? No match for '{intent.target_hint}'."
        )
    return ChangeItem(
        cid,
        intent,
        Scope.CREDIT,
        ItemClass.GREEN,
        (),
        _negate(target.lines, cid, target.quantity),
        cites=target.position,
    )


def _replace_material(
    cid: str, intent: ChangeIntent, target: FrozenItem | None, ctx: PricingContext
) -> ChangeItem:
    param = _material_param(target, intent.new_material or "", ctx) if target else None
    if target is None or param is None:
        return _unclear(cid, intent, "Which item should change material, and to which one?")
    new_params = {**target.params, param: intent.new_material or ""}
    priced = classify(
        ItemRequest(
            cid, intent.evidence, target.template_id, new_params, D("1"), quantity=target.quantity
        ),
        ctx,
    )
    return ChangeItem(
        cid,
        intent,
        Scope.NEW,
        priced.classification.item_class,
        priced.classification.reasons,
        _net_out(priced.lines, target.lines, cid),
        cites=target.position,
    )


def _add(
    cid: str, intent: ChangeIntent, target: FrozenItem | None, ctx: PricingContext
) -> ChangeItem:
    extracted = intent.item
    if extracted is None:
        return _unclear(cid, intent, "What exactly should be added, and in which size?")
    same = (
        target is not None
        and extracted.template_id == target.template_id
        and (not extracted.params or dict(extracted.params) == dict(target.params))
    )
    if target is not None and same:
        return ChangeItem(
            cid,
            intent,
            Scope.NEW,
            ItemClass.GREEN,
            (),
            _frozen_rate_copy(target, cid, extracted.quantity),
            cites=target.position,
        )
    priced = classify(
        ItemRequest(
            cid,
            extracted.description,
            extracted.template_id,
            extracted.params,
            D(str(extracted.confidence)),
            extracted.custom,
            extracted.quantity,
        ),
        ctx,
    )
    return ChangeItem(
        cid,
        intent,
        Scope.NEW,
        priced.classification.item_class,
        priced.classification.reasons,
        list(priced.lines),
    )


_Handler = Callable[[str, ChangeIntent, FrozenItem | None, PricingContext], ChangeItem]
_HANDLERS: dict[ChangeAction, _Handler] = {
    ChangeAction.MOVE: _move,
    ChangeAction.REMOVE: _remove,
    ChangeAction.REPLACE_MATERIAL: _replace_material,
    ChangeAction.ADD: _add,
}


def scope_check(
    change_id: str, intent: ChangeIntent, baseline: Sequence[FrozenItem], ctx: PricingContext
) -> ChangeItem:
    handler = _HANDLERS.get(intent.action)
    if handler is None:
        return _unclear(change_id, intent, "Could you describe this change in more detail?")
    return handler(change_id, intent, find_target(intent.target_hint, baseline, ctx), ctx)


@dataclass
class Project:
    project_id: str
    baseline: list[FrozenItem]
    revision_pause_threshold: Decimal
    changes: list[ChangeItem] = field(default_factory=list)
    acknowledged_ratio: Decimal = Decimal(0)
    review_pending_ratio: Decimal | None = None

    @property
    def baseline_net(self) -> Decimal:
        return sum((b.net for b in self.baseline), D(0))

    def approved(self) -> list[ChangeItem]:
        return [c for c in self.changes if c.gate is Gate.CLIENT_APPROVED]

    @property
    def current_net(self) -> Decimal:
        return self.baseline_net + sum((c.delta for c in self.approved()), D(0))

    @property
    def change_pct(self) -> Decimal:
        return ((self.current_net - self.baseline_net) / self.baseline_net).quantize(D("0.001"))

    def revision_ratio(self) -> Decimal:
        """Cumulative revision volume: absolute values, so credits count as revisions too."""
        volume = sum((abs(c.delta) for c in self.changes if c.gate is not Gate.BLOCKED), D(0))
        return volume / self.baseline_net

    @property
    def in_revision_review(self) -> bool:
        return self.review_pending_ratio is not None

    def acknowledge_revision_review(self) -> None:
        """The owner accepts revisions up to the level that triggered the review."""
        if self.review_pending_ratio is None:
            raise GuardError("No revision review is pending")
        self.acknowledged_ratio = max(self.review_pending_ratio, self.revision_ratio())
        self.review_pending_ratio = None

    def approve_internal(self, change: ChangeItem) -> None:
        if change.scope is Scope.UNCLEAR:
            raise GuardError("Unclear changes need an answer before approval")
        if change.item_class is ItemClass.YELLOW and not change.resolved_by:
            raise GuardError("Yellow change items must be priced by a person first")
        if any(not ln.is_sourced for ln in change.lines):
            raise GuardError("Every change line needs a source")
        if self.in_revision_review:
            raise GuardError("Revision review: the owner must acknowledge before more changes")
        counted = change.gate is not Gate.BLOCKED
        prospective = self.revision_ratio() + (
            D(0) if counted else abs(change.delta) / self.baseline_net
        )
        if prospective - self.acknowledged_ratio > self.revision_pause_threshold:
            self.review_pending_ratio = prospective
            raise GuardError(
                "This change takes revisions above the pause threshold. "
                "Revision review: the owner must acknowledge first"
            )
        change.gate = Gate.INTERNAL_APPROVED

    def approve_by_client(self, change: ChangeItem) -> None:
        if change.gate is not Gate.INTERNAL_APPROVED:
            raise GuardError("The owner has not approved this change for sending")
        change.gate = Gate.CLIENT_APPROVED

    def invoice_lines(self) -> list[Line]:
        """Baseline plus client-approved deltas. INCLUDED and blocked items add nothing."""
        lines = [ln for b in self.baseline for ln in b.lines]
        return lines + [ln for c in self.approved() for ln in c.lines]

    def no_charge_items(self) -> list[ChangeItem]:
        return [c for c in self.changes if c.scope is Scope.INCLUDED]


def money_header(project: Project) -> str:
    return (
        f"Original quote {cents(project.baseline_net)} EUR, current "
        f"{cents(project.current_net)} EUR, changes {project.change_pct:.1%}"
    )
