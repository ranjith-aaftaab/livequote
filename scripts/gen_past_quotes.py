"""Regenerate data/seed/past_quotes.csv: 15 fictional past jobs priced by the engine, seed 42.

Actuals are simulated from overrun categories so the reference class has something to learn
from. Replace with ShopfitCo's real history via data/intake/past_quotes.csv (CALIBRATION.md).
"""

import csv
import json
import random
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.pricing.catalogue import load_labour, load_materials, load_policy  # noqa: E402
from app.pricing.engine import ItemRequest, PricingContext, classify  # noqa: E402
from app.pricing.quote import totals  # noqa: E402
from app.pricing.templates import load_templates  # noqa: E402

ctx = PricingContext(load_templates(), load_materials(), load_labour(), load_policy(),
                     date(2026, 11, 15))
rng = random.Random(42)


def C(l, bm, tm, sh=1):  # noqa: ANN001, ANN201, E741, N802
    return ("counter", {"length": str(l), "depth": "700", "height": "1050", "body_material": bm,
                        "top_material": tm, "shelves": str(sh)})


def S(w, h, n, m):  # noqa: ANN001, ANN201, N802
    return ("shelf", {"width": str(w), "height": str(h), "depth": "400", "shelves": str(n),
                      "material": m})


def W(w, h, m):  # noqa: ANN001, ANN201, N802
    return ("wall_panel", {"width": str(w), "height": str(h), "material": m})


def K(w, h, d, m):  # noqa: ANN001, ANN201, N802
    return ("cabinet", {"width": str(w), "height": str(h), "depth": "600", "doors": str(d),
                        "material": m, "drawers": "0"})


def P(l, w, s):  # noqa: ANN001, ANN201, E741, N802
    return ("platform", {"length": str(l), "width": str(w), "height": "200", "surface": s})


def T(l, w, mat, base):  # noqa: ANN001, ANN201, E741, N802
    return ("table", {"length": str(l), "width": str(w), "height": "750", "top_material": mat,
                      "top_thickness": "27", "base_type": base, "finish": "hard_wax_oil"})


JOBS = [
    ("PQ-01", "cafe", "Café counter and back shelving, Fürth", [(C(3200, "oak_veneer", "solid_oak", 2), 1), (S(1200, 2200, 5, "oak_veneer"), 4), (T(1200, 700, "oak", "steel"), 6)]),
    ("PQ-02", "retail", "Boutique wall panelling and display shelves, Nuremberg", [(W(9000, 2600, "oak_veneer"), 1), (S(1000, 2400, 6, "melamine_white"), 10)]),
    ("PQ-03", "office", "Reception desk, Erlangen", [(C(2800, "mdf_lacquer", "hpl_compact", 1), 1), (K(1200, 900, 2, "mdf_lacquer"), 2), (W(4000, 2600, "oak_veneer"), 1)]),
    ("PQ-04", "bakery", "Bakery sales counter and cabinets, Schwabach", [(C(4800, "melamine_white", "laminate_white", 2), 1), (K(1200, 900, 2, "melamine_white"), 6)]),
    ("PQ-05", "retail", "Shoe shop fit-out, Bamberg", [(S(1000, 2400, 6, "birch_plywood"), 16), (P(4000, 2000, "oak_veneer"), 2), (C(2400, "oak_veneer", "solid_oak", 1), 1), (W(8000, 2800, "birch_plywood"), 1)]),
    ("PQ-06", "cafe", "Café tables, Nuremberg", [(T(800, 800, "oak", "steel"), 14), (T(1600, 800, "oak", "steel"), 4)]),
    ("PQ-07", "office", "Meeting table and sideboards, Nuremberg", [(T(3200, 1200, "oak", "timber"), 2), (K(1800, 800, 3, "oak_veneer"), 5), (W(6000, 2600, "walnut_veneer"), 1)]),
    ("PQ-08", "showroom", "Showroom platforms and panels, Fürth", [(P(6000, 3000, "linoleum"), 3), (W(10000, 3000, "mdf_lacquer"), 2)]),
    ("PQ-09", "retail", "Pharmacy back-wall cabinets, Erlangen", [(K(1000, 2200, 2, "melamine_white"), 14), (C(3600, "melamine_white", "laminate_white", 2), 1)]),
    ("PQ-10", "cafe", "Ice-cream parlour counter, Nuremberg", [(C(5200, "mdf_lacquer", "hpl_compact", 3), 1), (W(6000, 2400, "mdf_lacquer"), 1)]),
    ("PQ-11", "bakery", "Bakery shelving refresh, Ansbach", [(S(1200, 2000, 4, "melamine_oak"), 10), (C(2400, "melamine_oak", "laminate_oak", 1), 1)]),
    ("PQ-12", "retail", "Concept store full fit-out, Nuremberg", [(S(1000, 2600, 6, "oak_veneer"), 36), (C(4200, "oak_veneer", "solid_oak", 3), 3), (P(5000, 3000, "oak_veneer"), 2), (W(7000, 3000, "oak_veneer"), 2), (T(2000, 900, "oak", "steel"), 4)]),
    ("PQ-13", "office", "Co-working desks, Erlangen", [(T(1600, 800, "beech", "steel"), 18)]),
    ("PQ-14", "showroom", "Bike showroom wall system, Fürth", [(W(8000, 3000, "birch_plywood"), 2), (S(1200, 2400, 5, "birch_plywood"), 12), (C(3000, "melamine_oak", "laminate_oak", 2), 1)]),
    ("PQ-15", "cafe", "Restaurant bar and wall panels, Nuremberg", [(C(6000, "oak_veneer", "solid_oak", 3), 1), (W(12000, 2800, "walnut_veneer"), 1), (K(1500, 900, 3, "oak_veneer"), 4)]),
]
CATS = {"cafe": ["revisions", "setup", "revisions"], "retail": ["revisions", "site_conditions", "setup"],
        "office": ["setup", "none"], "bakery": ["setup", "material_waste"], "showroom": ["revisions", "site_conditions"]}
NOTES = {"revisions": "client changes absorbed without price update", "setup": "workshop setup not priced",
         "site_conditions": "uneven floor and late access", "material_waste": "offcuts above plan", "none": "ran to plan"}
rows = []
for qid, ptype, desc, items in JOBS:
    reqs, lines = [], []
    for i, ((tid, params), q) in enumerate(items, 1):
        r = classify(ItemRequest(str(i), desc, tid, params, Decimal("0.95"), quantity=q), ctx)
        assert r.classification.item_class.value == "GREEN", (qid, r.classification)
        lines += r.lines
        reqs.append({"template_id": tid, "params": params, "quantity": q})
    hours = sum((ln.qty for ln in lines if ln.unit == "h"), Decimal(0))
    mat = sum((ln.cost_total for ln in lines if ln.unit != "h"), Decimal(0))
    net = totals(lines, ctx.policy).net
    f = Decimal(str(round(rng.uniform(0.86, 1.08), 3)))
    cat = rng.choice(CATS[ptype])
    oh = {"revisions": rng.uniform(0.18, 0.35), "setup": rng.uniform(0.10, 0.22), "site_conditions": rng.uniform(0.08, 0.2),
          "material_waste": rng.uniform(0.04, 0.10), "none": rng.uniform(-0.03, 0.04)}[cat]
    om = {"revisions": rng.uniform(0.08, 0.2), "setup": rng.uniform(0.0, 0.05), "site_conditions": rng.uniform(0.02, 0.08),
          "material_waste": rng.uniform(0.10, 0.18), "none": rng.uniform(-0.03, 0.03)}[cat]
    rows.append([qid, ptype, desc, json.dumps(reqs), str((net * f).quantize(Decimal(1))), str(hours.quantize(Decimal("0.1"))),
                 str(mat.quantize(Decimal(1))), str((hours * Decimal(str(1 + oh))).quantize(Decimal("0.1"))),
                 str((mat * Decimal(str(1 + om))).quantize(Decimal(1))), cat, NOTES[cat],
                 f"2026-0{rng.randint(1, 9)}-1{rng.randint(0, 9)}"])
out = ROOT / "data" / "seed" / "past_quotes.csv"
with out.open("w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh)
    w.writerow("quote_id,project_type,description,items_json,quoted_net,quoted_hours,quoted_material_cost,actual_hours,actual_material_cost,overrun_category,notes,quote_date".split(","))
    w.writerows(rows)
print(f"{len(rows)} past jobs written")  # noqa: T201
