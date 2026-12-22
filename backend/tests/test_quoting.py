"""T1-T3, T6, T7, T19-T21, T23, T27: classification, sources and the send gate."""

from dataclasses import replace
from datetime import UTC, date, datetime

import pytest

from app.pricing.catalogue import load_materials
from app.pricing.engine import PricingContext, classify, setup_line
from app.pricing.lines import ItemClass, Reason, SourceKind
from app.pricing.money import D
from app.pricing.quote import QuoteDraft, manual_line, totals
from app.pricing.reference import (
    blended_rate,
    hidden_cost_suggestions,
    item_size,
    load_past_jobs,
    rough_range,
)
from tests.conftest import GOLDEN_TABLE, item

COUNTER = {
    "length": "3200",
    "depth": "700",
    "height": "1050",
    "body_material": "oak_veneer",
    "top_material": "solid_oak",
    "shelves": "2",
}
SHELF = {
    "width": "1000",
    "height": "2200",
    "depth": "400",
    "shelves": "5",
    "material": "oak_veneer",
}


def test_t1_full_enquiry_every_line_sourced(ctx: PricingContext) -> None:
    items = [
        classify(item("1", "counter", **COUNTER), ctx),
        classify(item("2", "shelf", quantity=4, **SHELF), ctx),
        classify(item("3", "table", **GOLDEN_TABLE), ctx),
    ]
    assert all(i.classification.item_class is ItemClass.GREEN for i in items)
    draft = QuoteDraft.from_items(items, setup_line(ctx))
    assert draft.lines
    assert all(ln.is_sourced for ln in draft.lines)
    assert draft.sendable
    kinds = {ln.source.kind for ln in draft.lines if ln.source}
    assert kinds == {SourceKind.CATALOGUE, SourceKind.LABOUR, SourceKind.POLICY}


def test_t2_paint_without_area_asks_and_blocks(ctx: PricingContext) -> None:
    priced = classify(item("1", "wall_painting"), ctx)
    assert priced.classification.item_class is ItemClass.YELLOW
    assert Reason.MISSING_PARAMETER in priced.classification.reasons
    assert priced.classification.questions == ("What is the area m2 in m2 of the wall painting?",)
    assert not QuoteDraft.from_items([priced]).sendable


def test_t3_unknown_material_combination_is_missing_price(ctx: PricingContext) -> None:
    params = {**GOLDEN_TABLE, "top_material": "ash", "top_thickness": "40"}
    priced = classify(item("1", "table", **params), ctx)
    assert priced.classification.item_class is ItemClass.YELLOW
    assert Reason.MISSING_PRICE in priced.classification.reasons
    assert any("has no source" in b for b in QuoteDraft.from_items([priced]).blockers())


def test_t6_rough_range_contains_precise_total(ctx: PricingContext) -> None:
    jobs = load_past_jobs()
    enquiries = [
        (
            "cafe counter shelving tables Nuremberg",
            [("counter", COUNTER, 1), ("shelf", SHELF, 4), ("table", GOLDEN_TABLE, 6)],
        ),
        ("retail shop shelving and counter", [("shelf", SHELF, 12), ("counter", COUNTER, 1)]),
        (
            "office meeting table",
            [
                (
                    "table",
                    {**GOLDEN_TABLE, "length": "3200", "width": "1200", "base_type": "timber"},
                    2,
                )
            ],
        ),
    ]
    for text, specs in enquiries:
        priced = [
            classify(item(str(n), t, quantity=q, **p), ctx) for n, (t, p, q) in enumerate(specs, 1)
        ]
        precise = totals([ln for p in priced for ln in p.lines], ctx.policy).net
        size = sum((item_size(ctx.templates[t], p, q) or D(0) for t, p, q in specs), D(0))
        rr = rough_range(text, size, jobs, ctx.templates)
        assert rr.p20 <= precise <= rr.p80, (text, rr, precise)


def test_t7_setup_suggested_from_reference_class() -> None:
    jobs = load_past_jobs()
    rate = blended_rate([D(58), D(52), D(42)])
    suggestions = hidden_cost_suggestions(jobs, rate, has_setup_line=False)
    assert suggestions and suggestions[0].startswith("workshop_setup")
    assert hidden_cost_suggestions(jobs, rate, has_setup_line=True) == []


def test_t19_table_without_height_is_yellow_with_question(ctx: PricingContext) -> None:
    params = {k: v for k, v in GOLDEN_TABLE.items() if k != "height"}
    priced = classify(item("1", "table", **params), ctx)
    assert priced.classification.item_class is ItemClass.YELLOW
    assert priced.classification.reasons == (Reason.MISSING_PARAMETER,)
    assert priced.classification.questions == ("What is the height in mm of the table?",)


def test_t20_unknown_object_is_no_template(ctx: PricingContext) -> None:
    priced = classify(item("1", None), ctx)
    assert priced.classification.item_class is ItemClass.YELLOW
    assert priced.classification.reasons == (Reason.NO_TEMPLATE,)


def test_t21_stale_price_is_yellow(ctx: PricingContext) -> None:
    catalogue = dict(ctx.catalogue)
    oak = catalogue["SW-OAK-GP-27"]
    catalogue["SW-OAK-GP-27"] = replace(oak, price_date=date(2026, 6, 1))  # 197 days old
    priced = classify(item("1", "table", **GOLDEN_TABLE), replace(ctx, catalogue=catalogue))
    assert priced.classification.item_class is ItemClass.YELLOW
    assert Reason.STALE_PRICE in priced.classification.reasons
    catalogue["SW-OAK-GP-27"] = replace(oak, price_date=date(2026, 6, 18))  # exactly 180 days
    fresh = classify(item("1", "table", **GOLDEN_TABLE), replace(ctx, catalogue=catalogue))
    assert fresh.classification.item_class is ItemClass.GREEN


def test_low_confidence_is_never_green(ctx: PricingContext) -> None:
    priced = classify(item("1", "table", confidence="0.79", **GOLDEN_TABLE), ctx)
    assert priced.classification.item_class is ItemClass.YELLOW
    assert Reason.LOW_CONFIDENCE in priced.classification.reasons


def test_display_case_needs_manual_confirmation(ctx: PricingContext) -> None:
    priced = classify(
        item(
            "1",
            "display_case",
            width="1200",
            height="1400",
            depth="500",
            body_material="oak_veneer",
        ),
        ctx,
    )
    assert priced.classification.reasons == (Reason.CUSTOM_BUILD,)


def test_t23_send_blocked_until_yellow_resolved(ctx: PricingContext) -> None:
    green = classify(item("1", "table", **GOLDEN_TABLE), ctx)
    yellow = classify(item("2", None), ctx)
    draft = QuoteDraft.from_items([green, yellow])
    assert draft.open_items() == ["2"]
    assert not draft.sendable
    at = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)
    with pytest.raises(ValueError, match="reason"):
        manual_line(
            "2.1",
            "2",
            description="Climbing wall",
            qty=D(1),
            unit="pc",
            unit_price=D(4200),
            user="owner",
            reason=" ",
            policy=ctx.policy,
            at=at,
        )
    line = manual_line(
        "2.1",
        "2",
        description="Climbing wall module",
        qty=D(1),
        unit="pc",
        unit_price=D("4200"),
        user="owner",
        reason="supplier quote 2026-12-14",
        policy=ctx.policy,
        at=at,
    )
    draft.resolve_item("2", [line], user="owner")
    assert draft.sendable
    assert draft.resolved_items == {"2": "owner"}


def test_t27_catalogue_change_does_not_touch_existing_drafts(ctx: PricingContext) -> None:
    draft = QuoteDraft.from_items([classify(item("1", "table", **GOLDEN_TABLE), ctx)])
    before = totals(draft.lines, ctx.policy).net
    catalogue = load_materials()
    catalogue["SW-OAK-GP-27"] = replace(catalogue["SW-OAK-GP-27"], price_net=D("117.60"))
    repriced = classify(item("1", "table", **GOLDEN_TABLE), replace(ctx, catalogue=catalogue))
    assert totals(draft.lines, ctx.policy).net == before == D("719.40")
    assert totals(repriced.lines, ctx.policy).net > before


def test_margin_matches_markup(ctx: PricingContext) -> None:
    t = totals(classify(item("1", "table", **GOLDEN_TABLE), ctx).lines, ctx.policy)
    assert D("0.24") < t.margin_pct < D("0.25")
    assert not t.below_margin_warning
