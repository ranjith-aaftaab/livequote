"""T8-T14, T28: site changes against the frozen Café Lindner quote."""

from dataclasses import replace

import pytest

from app.domain.changes import FrozenItem, Gate, Lane, Project, Scope, money_header, scope_check
from app.domain.quoting import GuardError
from app.llm.schemas import ChangeAction, ChangeExtraction, ChangeIntent, ExtractedItem
from app.pricing.engine import ItemRequest, PricingContext, classify
from app.pricing.lines import ItemClass, Reason
from app.pricing.money import D
from app.pricing.reconcile import reconcile

COUNTER = {
    "length": "3600",
    "depth": "700",
    "height": "1050",
    "body_material": "oak_veneer",
    "top_material": "laminate_oak",
    "shelves": "2",
}
SHELF = {
    "width": "1000",
    "height": "2200",
    "depth": "400",
    "shelves": "5",
    "material": "oak_veneer",
}
PANEL = {"width": "9000", "height": "2600", "material": "oak_veneer"}
DISPLAY = {"width": "1200", "height": "1400", "depth": "500", "body_material": "oak_veneer"}


def frozen(
    ctx: PricingContext, pos: str, template: str, params: dict[str, str], qty: int = 1
) -> FrozenItem:
    priced = classify(ItemRequest(pos, template, template, params, D("0.95"), quantity=qty), ctx)
    lines = tuple(
        replace(ln, line_id=f"{pos}.{n}", item_ref=pos) for n, ln in enumerate(priced.lines, 1)
    )
    return FrozenItem(pos, template, template, params, qty, lines)


@pytest.fixture
def project(ctx: PricingContext) -> Project:
    baseline = [
        frozen(ctx, "4.2", "counter", COUNTER),
        frozen(ctx, "4.3", "shelf", SHELF, 6),
        frozen(ctx, "4.4", "wall_panel", PANEL),
        frozen(ctx, "4.5", "display_case", DISPLAY),
        frozen(ctx, "4.6", "display_case", DISPLAY),
    ]
    return Project("P-LINDNER", baseline, ctx.policy.revision_pause_threshold)


def intent(
    action: ChangeAction,
    hint: str | None,
    evidence: str,
    new_material: str | None = None,
    extracted: ExtractedItem | None = None,
) -> ChangeIntent:
    return ChangeIntent(
        action=action,
        target_hint=hint,
        evidence=evidence,
        new_material=new_material,
        item=extracted,
    )


ADD_SHELF = intent(
    ChangeAction.ADD,
    "shelf",
    "one more shelf like the others",
    extracted=ExtractedItem(
        description="shelf", template_id="shelf", confidence=0.9, evidence="one more shelf"
    ),
)
OAK_TOP = intent(
    ChangeAction.REPLACE_MATERIAL,
    "counter",
    "counter in oak instead of laminate",
    new_material="solid_oak",
)
MOVE = intent(ChangeAction.MOVE, "counter", "move the counter 50 cm")
DROP = intent(ChangeAction.REMOVE, "second display", "drop the second display")
MEZZ = intent(
    ChangeAction.ADD,
    None,
    "add a mezzanine level",
    extracted=ExtractedItem(
        description="mezzanine level",
        template_id=None,
        confidence=0.9,
        evidence="add a mezzanine level",
    ),
)


def test_t8_one_more_shelf_at_accepted_rate(project: Project, ctx: PricingContext) -> None:
    c = scope_check("C1", ADD_SHELF, project.baseline, ctx)
    shelf = project.baseline[1]
    assert (c.scope, c.item_class, c.cites) == (Scope.NEW, ItemClass.GREEN, "4.3")
    assert [ln.unit_price for ln in c.lines] == [ln.unit_price for ln in shelf.lines]
    assert abs(c.delta - shelf.net / 6) <= D("0.01") * len(c.lines)


def test_t9_material_change_prices_difference_only(project: Project, ctx: PricingContext) -> None:
    c = scope_check("C2", OAK_TOP, project.baseline, ctx)
    assert (c.scope, c.item_class) == (Scope.NEW, ItemClass.GREEN)
    assert len(c.lines) == 2  # new oak top line and a credit for the laminate top line
    assert {ln.qty > 0 for ln in c.lines} == {True, False}
    full = classify(
        ItemRequest("x", "", "counter", {**COUNTER, "top_material": "solid_oak"}, D("0.95")), ctx
    )
    assert c.delta == sum((ln.total for ln in full.lines), D(0)) - project.baseline[0].net


def test_t10_move_is_included(project: Project, ctx: PricingContext) -> None:
    c = scope_check("C3", MOVE, project.baseline, ctx)
    assert (c.scope, c.cites, c.delta, c.lane) == (Scope.INCLUDED, "4.2", D(0), Lane.INCLUDED)


def test_t11_drop_second_display_is_credit(project: Project, ctx: PricingContext) -> None:
    c = scope_check("C4", DROP, project.baseline, ctx)
    assert (c.scope, c.cites) == (Scope.CREDIT, "4.6")
    assert c.delta == -project.baseline[4].net
    assert c.lane is Lane.CREDIT


def test_t12_mezzanine_yellow_and_blocked(project: Project, ctx: PricingContext) -> None:
    c = scope_check("C5", MEZZ, project.baseline, ctx)
    project.changes.append(c)
    assert (c.scope, c.item_class, c.reasons) == (
        Scope.NEW,
        ItemClass.YELLOW,
        (Reason.NO_TEMPLATE,),
    )
    assert c.gate is Gate.BLOCKED and not c.work_allowed
    with pytest.raises(GuardError, match="priced by a person"):
        project.approve_internal(c)


def test_t13_four_changes_one_voice_note(project: Project, ctx: PricingContext) -> None:
    note = ChangeExtraction(changes=[ADD_SHELF, OAK_TOP, MOVE, MEZZ])
    lanes = [
        scope_check(f"C{i}", ch, project.baseline, ctx).lane for i, ch in enumerate(note.changes, 1)
    ]
    assert lanes == [Lane.GREEN, Lane.GREEN, Lane.INCLUDED, Lane.YELLOW]


def test_unmatched_target_is_unclear(project: Project, ctx: PricingContext) -> None:
    c = scope_check(
        "C9", intent(ChangeAction.REMOVE, "the bench", "remove the bench"), project.baseline, ctx
    )
    assert c.scope is Scope.UNCLEAR and c.question


def test_t14_invoice_is_baseline_plus_approved_changes(
    project: Project, ctx: PricingContext
) -> None:
    shelf = scope_check("C1", ADD_SHELF, project.baseline, ctx)
    oak = scope_check("C2", OAK_TOP, project.baseline, ctx)
    move = scope_check("C3", MOVE, project.baseline, ctx)
    project.changes += [shelf, oak, move]
    project.approve_internal(shelf)
    project.approve_by_client(shelf)
    project.approve_internal(oak)  # owner approved, client has not: excluded
    invoice = project.invoice_lines()
    result = reconcile([ln for b in project.baseline for ln in b.lines], shelf.lines, invoice)
    assert result.difference == D("0.00")
    assert result.invoice_net == project.baseline_net + shelf.delta
    assert not oak.work_allowed and shelf.work_allowed
    assert project.no_charge_items() == [move]
    assert money_header(project).startswith(f"Original quote {project.baseline_net} EUR")


def test_client_cannot_approve_unreviewed_change(project: Project, ctx: PricingContext) -> None:
    c = scope_check("C1", ADD_SHELF, project.baseline, ctx)
    with pytest.raises(GuardError, match="owner has not approved"):
        project.approve_by_client(c)


def test_t28_revision_review_above_ten_percent(project: Project, ctx: PricingContext) -> None:
    big = intent(
        ChangeAction.ADD,
        "shelf",
        "four more shelves like the others",
        extracted=ExtractedItem(
            description="shelf",
            template_id="shelf",
            quantity=4,
            confidence=0.9,
            evidence="four more shelves",
        ),
    )
    first = scope_check("C1", ADD_SHELF, project.baseline, ctx)
    second = scope_check("C2", OAK_TOP, project.baseline, ctx)
    third = scope_check("C3", big, project.baseline, ctx)
    project.changes += [first, second, third]
    project.approve_internal(first)
    project.approve_internal(second)
    assert project.revision_ratio() < D("0.10")
    with pytest.raises(GuardError, match="Revision review"):
        project.approve_internal(third)  # would push revisions above 10 percent
    assert third.gate is Gate.BLOCKED
    assert project.in_revision_review
    fourth = scope_check("C4", ADD_SHELF, project.baseline, ctx)
    project.changes.append(fourth)
    with pytest.raises(GuardError, match="acknowledge"):
        project.approve_internal(fourth)
    project.acknowledge_revision_review()
    assert not project.in_revision_review
    project.approve_internal(third)
    project.approve_internal(fourth)
    assert (third.gate, fourth.gate) == (Gate.INTERNAL_APPROVED, Gate.INTERNAL_APPROVED)
    with pytest.raises(GuardError, match="No revision review"):
        project.acknowledge_revision_review()
