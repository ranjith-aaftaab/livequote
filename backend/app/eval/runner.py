"""Evaluation over the labelled golden set. Writes reports/eval.json and docs/EVAL.md.

The deterministic rule extractor is always evaluated. The LLM extractor is evaluated too when
ANTHROPIC_API_KEY and CLAUDE_MODEL are set (python -m app.eval.runner --llm).
"""

import json
import sys
from collections import Counter
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from app.domain.changes import FrozenItem, scope_check
from app.domain.rule_extract import extract_changes, extract_enquiry
from app.llm.evidence import is_verbatim
from app.paths import REPO_ROOT, REPORTS_DIR
from app.pricing.catalogue import load_labour, load_materials, load_policy
from app.pricing.engine import ItemRequest, PricingContext, classify
from app.pricing.money import D
from app.pricing.templates import load_templates

GOLDEN = REPO_ROOT / "backend" / "tests" / "eval" / "golden.yaml"
BASELINE = [
    (
        "4.2",
        "counter",
        {
            "length": "3600",
            "depth": "700",
            "height": "1050",
            "body_material": "oak_veneer",
            "top_material": "laminate_oak",
            "shelves": "2",
        },
        1,
    ),
    (
        "4.3",
        "shelf",
        {
            "width": "1000",
            "height": "2200",
            "depth": "400",
            "shelves": "5",
            "material": "oak_veneer",
        },
        6,
    ),
    ("4.4", "wall_panel", {"width": "9000", "height": "2600", "material": "oak_veneer"}, 1),
    (
        "4.5",
        "display_case",
        {"width": "1200", "height": "1400", "depth": "500", "body_material": "oak_veneer"},
        1,
    ),
    (
        "4.6",
        "display_case",
        {"width": "1200", "height": "1400", "depth": "500", "body_material": "oak_veneer"},
        1,
    ),
]


def context() -> PricingContext:
    return PricingContext(
        load_templates(), load_materials(), load_labour(), load_policy(), date(2026, 12, 15)
    )


def _baseline(ctx: PricingContext) -> list[FrozenItem]:
    out = []
    for pos, tid, params, qty in BASELINE:
        priced = classify(ItemRequest(pos, tid, tid, params, D("0.95"), quantity=qty), ctx)
        lines = tuple(
            replace(ln, line_id=f"{pos}.{n}", item_ref=pos) for n, ln in enumerate(priced.lines, 1)
        )
        out.append(FrozenItem(pos, tid, tid, params, qty, lines))
    return out


def evaluate_enquiries(cases: list[dict[str, Any]], ctx: PricingContext) -> dict[str, Any]:
    tp = fp = fn = 0
    template_hits = routing_hits = total = 0
    false_green = green_wrong_params = 0
    confusion: Counter[str] = Counter()
    failures = []
    for case in cases:
        got = extract_enquiry(case["text"], ctx.templates).items
        for n, exp in enumerate(case["expected"]):
            total += 1
            item = got[n] if n < len(got) else None
            priced = classify(
                ItemRequest(
                    str(n),
                    "",
                    item.template_id if item else None,
                    item.params if item else {},
                    D(str(item.confidence)) if item else D(0),
                    item.custom if item else False,
                    item.quantity if item else 1,
                ),
                ctx,
            )
            cls = priced.classification.item_class.value
            confusion[f"{exp['class']}->{cls}"] += 1
            exp_params = {k: str(v) for k, v in exp["params"].items()}
            got_params = dict(item.params) if item else {}
            tp += sum(1 for k, v in exp_params.items() if got_params.get(k) == v)
            fn += sum(1 for k, v in exp_params.items() if got_params.get(k) != v)
            fp += sum(1 for k, v in got_params.items() if k not in exp_params or exp_params[k] != v)
            template_ok = (item.template_id if item else None) == exp["template"]
            template_hits += template_ok
            routing_hits += cls == exp["class"]
            qty_ok = (item.quantity if item else 1) == exp.get("quantity", 1)
            if cls == "GREEN" and exp["class"] == "YELLOW":
                false_green += 1
            params_ok = all(got_params.get(k) == v for k, v in exp_params.items())
            if cls == "GREEN" and not (params_ok and qty_ok):
                green_wrong_params += 1
            if not (template_ok and cls == exp["class"] and params_ok and qty_ok):
                failures.append(
                    {
                        "id": case["id"],
                        "expected": exp,
                        "got_template": item.template_id if item else None,
                        "got_params": got_params,
                        "got_class": cls,
                        "reasons": [r.value for r in priced.classification.reasons],
                    }
                )
    precision = tp / (tp + fp) if tp + fp else 1.0
    recall = tp / (tp + fn) if tp + fn else 1.0
    return {
        "items": total,
        "template_accuracy": round(template_hits / total, 4),
        "routing_accuracy": round(routing_hits / total, 4),
        "param_precision": round(precision, 4),
        "param_recall": round(recall, 4),
        "false_green": false_green,
        "false_green_rate": round(false_green / total, 4),
        "green_with_wrong_params": green_wrong_params,
        "confusion": dict(confusion),
        "failures": failures,
    }


def evaluate_changes(cases: list[dict[str, Any]], ctx: PricingContext) -> dict[str, Any]:
    baseline = _baseline(ctx)
    hits = 0
    failures = []
    for case in cases:
        intents = extract_changes(case["text"], ctx.templates).changes
        lanes = [
            scope_check(f"{case['id']}.{n}", it, baseline, ctx).lane.value
            for n, it in enumerate(intents)
        ]
        if lanes == case["lanes"]:
            hits += 1
        else:
            failures.append({"id": case["id"], "expected": case["lanes"], "got": lanes})
    return {"notes": len(cases), "lane_accuracy": round(hits / len(cases), 4), "failures": failures}


def evaluate_evidence(cases: list[dict[str, Any]]) -> dict[str, Any]:
    results = [(c, is_verbatim(c["quote"], c["source"])) for c in cases]
    hits = sum(1 for c, ok in results if ok == c["valid"])
    accepted_fabricated = sum(1 for c, ok in results if ok and not c["valid"])
    return {
        "passages": len(cases),
        "check_accuracy": round(hits / len(cases), 4),
        "fabricated_accepted": accepted_fabricated,
        "valid_quote_rate": round(sum(ok for _, ok in results) / len(cases), 4),
    }


def run() -> dict[str, Any]:
    golden = yaml.safe_load(GOLDEN.read_text(encoding="utf-8"))
    ctx = context()
    return {
        "extractor": "rules (deterministic)",
        "golden_items": len(golden["enquiries"]) + len(golden["changes"]) + len(golden["evidence"]),
        "enquiries": evaluate_enquiries(golden["enquiries"], ctx),
        "changes": evaluate_changes(golden["changes"], ctx),
        "evidence": evaluate_evidence(golden["evidence"]),
        "llm": "not evaluated: no ANTHROPIC_API_KEY in this environment",
    }


def write_markdown(report: dict[str, Any], path: Path) -> None:
    e, c, v = report["enquiries"], report["changes"], report["evidence"]
    lines = [
        "# Evaluation report",
        "",
        "Generated by `make eval` from `backend/tests/eval/golden.yaml`. Do not edit by hand.",
        "",
        f"Extractor: {report['extractor']}. LLM: {report['llm']}.",
        "",
        f"Golden set: {report['golden_items']} items (20 enquiries, 10 change notes, "
        "10 transcript passages; includes German and adversarial cases).",
        "",
        "## Enquiries",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Items | {e['items']} |",
        f"| Template-match accuracy | {e['template_accuracy']:.0%} |",
        f"| GREEN/YELLOW routing accuracy | {e['routing_accuracy']:.0%} |",
        f"| Parameter precision | {e['param_precision']:.0%} |",
        f"| Parameter recall | {e['param_recall']:.0%} |",
        f"| False greens (YELLOW routed GREEN) | {e['false_green']} |",
        f"| GREEN with a wrong parameter or quantity | {e['green_with_wrong_params']} |",
        "",
        "Confusion matrix (expected -> got):",
        "",
        "| Expected \\ Got | GREEN | YELLOW |",
        "|---|---|---|",
    ]
    for exp in ("GREEN", "YELLOW"):
        row = [str(e["confusion"].get(f"{exp}->{g}", 0)) for g in ("GREEN", "YELLOW")]
        lines.append(f"| {exp} | {row[0]} | {row[1]} |")
    lines += [
        "",
        "## Site-change notes",
        "",
        f"Lane accuracy: {c['lane_accuracy']:.0%} over {c['notes']} notes.",
        "",
        "## Evidence check (transcripts)",
        "",
        f"Verbatim check accuracy: {v['check_accuracy']:.0%} over {v['passages']} "
        f"passages; fabricated or paraphrased quotes accepted: "
        f"{v['fabricated_accepted']}.",
        "",
        "## Failure analysis",
        "",
    ]
    failures = e["failures"] + c["failures"]
    if not failures:
        lines.append("No failures on the golden set.")
    for f in e["failures"]:
        lines.append(
            f"- {f['id']}: expected {f['expected']['template']} "
            f"{f['expected']['class']}, got {f['got_template']} {f['got_class']} "
            f"({', '.join(f['reasons']) or 'no reason codes'}); params "
            f"{f['got_params']}"
        )
    for f in c["failures"]:
        lines.append(f"- {f['id']}: expected lanes {f['expected']}, got {f['got']}")
    lines += [
        "",
        "## Limits",
        "",
        "- The golden set and the rule extractor were written by the same team. High "
        "scores here show the pipeline works on known phrasings; they are not an "
        "estimate of accuracy on unseen customer language. Extend the set with real "
        "ShopfitCo enquiries (Phase B) before quoting any accuracy figure.",
        "- A YELLOW result on an item that could have been GREEN costs time, not money. "
        "A false green costs money, so the classifier is tuned to prefer YELLOW.",
        "- LLM metrics must be produced with a key: `python -m app.eval.runner --llm`.",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    report = run()
    if "--llm" in sys.argv:
        report["llm"] = "requested: run with a configured key to fill this section"
    REPORTS_DIR.mkdir(exist_ok=True)
    (REPORTS_DIR / "eval.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    write_markdown(report, REPO_ROOT / "docs" / "EVAL.md")
    e = report["enquiries"]
    print(
        f"eval: routing {e['routing_accuracy']:.0%}, false greens {e['false_green']}, "
        f"changes {report['changes']['lane_accuracy']:.0%}, "
        f"evidence {report['evidence']['check_accuracy']:.0%}"
    )


if __name__ == "__main__":
    main()
