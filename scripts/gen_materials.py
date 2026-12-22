"""Regenerate data/seed/materials.csv. Indicative 2026 Franconia prices, all unverified."""

import csv
from pathlib import Path

T = "Timber wholesaler Franconia (example)"
S = "Steel trader Nuremberg (example)"
H = "Hardware specialist (example)"
G = "Glass workshop Fürth (example)"
P = "Paint and finishes trade (example)"
E = "Electrical wholesaler (example)"
X = "Service provider (example)"
WS = "indicative wholesale price, Franconia region"
WO = "sampled from public online shop"
DATE = "2026-11-02"
rows: list[list[str]] = []


def add(mid, name, cat, unit, pack, price, sup, src, wc, notes=""):  # noqa: ANN001, ANN201
    rows.append([mid, name, cat, unit, str(pack), f"{price:.2f}", sup, DATE, src, "false", wc, notes])


s1, s2 = 3.125, 5.796
for t, p2 in [(16, 38.50), (19, 43.90)]:
    add(f"SH-CHIP-RAW-{t}", f"Chipboard raw P2 {t} mm, 2800x2070", "sheet", "m2", s2, p2, T, WS, "sheet", "per sheet 2800x2070")
    add(f"SH-CHIP-MEL-{t}", f"Melamine-faced chipboard white {t} mm, 2800x2070", "sheet", "m2", s2, p2 * 1.55, T, WS, "sheet", "per sheet 2800x2070")
    add(f"SH-CHIP-MELD-{t}", f"Melamine-faced chipboard oak decor {t} mm, 2800x2070", "sheet", "m2", s2, p2 * 1.8, T, WS, "sheet", "per sheet 2800x2070")
for t, p in [(12, 29.50), (19, 42.90), (25, 55.90)]:
    add(f"SH-MDF-{t}", f"MDF raw {t} mm, 2500x1250", "sheet", "m2", s1, p, T, WS, "sheet", "per sheet 2500x1250")
add("SH-MDF-LAQ-19", "MDF lacquer-ready primed 19 mm, 2500x1250", "sheet", "m2", s1, 68.00, T, WS, "sheet")
add("SH-MDF-MR-19", "MDF moisture resistant 19 mm, 2500x1250", "sheet", "m2", s1, 57.50, T, WS, "sheet")
for t, p in [(12, 89.00), (18, 119.00), (21, 136.00), (24, 155.00)]:
    add(f"SH-BIRCH-{t}", f"Birch plywood BB/BB {t} mm, 2500x1250", "sheet", "m2", s1, p, T, WS, "sheet", "per sheet 2500x1250")
add("SH-BIRCH-FILM-18", "Birch plywood film-faced 18 mm, 2500x1250", "sheet", "m2", s1, 128.00, T, WS, "sheet")
for t, p in [(19, 74.00), (25, 89.00)]:
    add(f"SH-BLOCK-{t}", f"Blockboard spruce core {t} mm, 2500x1250", "sheet", "m2", s1, p, T, WS, "sheet")
add("SH-HPL-08", "HPL laminate 0.8 mm plain colour, 3050x1300", "sheet", "m2", 3.965, 58.00, T, WS, "sheet")
add("SH-HPL-COMP-12", "HPL compact panel 12 mm, 3050x1300", "sheet", "m2", 3.965, 395.00, T, WS, "sheet")
add("SH-VEN-OAK-19", "Oak-veneered MDF 19 mm, 2500x1250", "sheet", "m2", s1, 149.00, T, WS, "sheet")
add("SH-VEN-WAL-19", "Walnut-veneered MDF 19 mm, 2500x1250", "sheet", "m2", s1, 229.00, T, WS, "sheet")
add("SH-VEN-ASH-19", "Ash-veneered MDF 19 mm, 2500x1250", "sheet", "m2", s1, 159.00, T, WS, "sheet")
add("SH-OSB-18", "OSB/3 18 mm, 2500x1250", "sheet", "m2", s1, 24.90, T, WO, "sheet")
add("SH-OSB-22", "OSB/3 22 mm tongue and groove, 2500x675", "sheet", "m2", 1.6875, 15.90, T, WO, "sheet")
add("SH-HDF-3", "HDF back panel 3 mm white, 2800x2070", "sheet", "m2", s2, 19.80, T, WS, "sheet")
add("SH-PB-WORKTOP-38-OAK", "Laminate worktop oak decor 38 mm, 4100x600", "worktop", "m2", 2.46, 129.00, T, WS, "sheet")
add("SH-PB-WORKTOP-38-WHT", "Laminate worktop white 38 mm, 4100x600", "worktop", "m2", 2.46, 109.00, T, WS, "sheet")
add("SH-WORKTOP-OAK-40", "Solid oak worktop 40 mm, 3000x620", "worktop", "m2", 1.86, 359.00, T, WS, "solid_timber")
add("SH-GYP-125", "Plasterboard 12.5 mm, 2600x1250", "sheet", "m2", 3.25, 8.90, T, WO, "sheet")
for sp, name, ps in [("OAK", "Oak", {19: 86.0, 27: 112.0, 40: 158.0}), ("BEECH", "Beech", {19: 62.0, 27: 79.0, 40: 109.0}),
                     ("ASH", "Ash", {27: 94.0}), ("MAPLE", "Maple", {27: 124.0}),
                     ("SPRUCE", "Spruce", {19: 31.0, 27: 39.0, 40: 52.0}), ("PINE", "Pine", {19: 29.0, 27: 36.0})]:
    for t, p in ps.items():
        add(f"SW-{sp}-GP-{t}", f"{name} glued panel {t} mm, continuous lamella", "solid_timber", "m2", 1, p, T, WS, "solid_timber", "cut to size")
for sp, name, p in [("OAK", "Oak", 2450.0), ("BEECH", "Beech", 1350.0), ("ASH", "Ash", 1500.0), ("MAPLE", "Maple", 2100.0)]:
    add(f"SW-{sp}-PLANK", f"{name} sawn plank kiln-dried 52 mm", "solid_timber", "m3", 1, p, T, WS, "solid_timber")
for sz, p in [("24x48", 1.35), ("30x50", 1.75), ("40x60", 2.60), ("60x60", 3.90)]:
    add(f"SW-SPRUCE-BAT-{sz}", f"Spruce batten planed {sz} mm", "solid_timber", "m", 1, p, T, WO, "solid_timber")
for sz, p in [("80x80", 7.80), ("100x100", 11.90)]:
    add(f"SW-SPRUCE-KVH-{sz}", f"Structural timber KVH {sz} mm", "solid_timber", "m", 1, p, T, WS, "solid_timber")
add("SW-OAK-SQ-60", "Oak squared leg blank 60x60 mm", "solid_timber", "m", 1, 24.50, T, WS, "solid_timber")
add("SW-BEECH-SQ-50", "Beech squared leg blank 50x50 mm", "solid_timber", "m", 1, 11.80, T, WS, "solid_timber")
add("SW-OAK-RAIL-22x90", "Oak rail planed 22x90 mm", "solid_timber", "m", 1, 14.20, T, WS, "solid_timber")
add("SW-BEECH-RAIL-22x90", "Beech rail planed 22x90 mm", "solid_timber", "m", 1, 8.40, T, WS, "solid_timber")
for w, p in [(23, 0.42), (43, 0.69)]:
    add(f"ED-ABS-{w}-WHT", f"ABS edge band 2 mm white {w} mm", "edging", "m", 1, p, H, WS, "small_parts")
    add(f"ED-ABS-{w}-OAK", f"ABS edge band 2 mm oak decor {w} mm", "edging", "m", 1, p * 1.25, H, WS, "small_parts")
add("ED-SOLID-OAK-5x25", "Solid oak edging 5x25 mm", "edging", "m", 1, 2.90, T, WS, "solid_timber")
add("ED-VEN-OAK-24", "Oak veneer edge band pre-glued 24 mm", "edging", "m", 1, 0.95, H, WS, "small_parts")
add("ED-VENEER-OAK", "Oak veneer sheet 0.6 mm", "edging", "m2", 1, 14.50, T, WS, "sheet")
for sz, p in [("20x20x2", 3.20), ("30x30x2", 4.60), ("40x40x2", 6.40), ("50x50x3", 11.20), ("40x20x2", 4.90), ("60x40x3", 12.80)]:
    add(f"ME-STL-SQ-{sz}", f"Steel square/rect tube S235 {sz} mm", "metal", "m", 1, p, S, WS, "metal", "6 m lengths")
for d, p in [(25, 3.40), (33.7, 4.80), (42.4, 6.20)]:
    add(f"ME-STL-RT-{d}", f"Steel round tube {d} x 2 mm", "metal", "m", 1, p, S, WS, "metal")
for sz, p in [("30x5", 2.10), ("40x5", 2.70), ("50x8", 5.40)]:
    add(f"ME-STL-FLAT-{sz}", f"Steel flat bar {sz} mm", "metal", "m", 1, p, S, WS, "metal")
for sz, p in [("30x30x3", 2.60), ("40x40x4", 4.10)]:
    add(f"ME-STL-ANG-{sz}", f"Steel angle {sz} mm", "metal", "m", 1, p, S, WS, "metal")
add("ME-SS-SHEET-1", "Stainless steel sheet 1.4301 1.0 mm brushed", "metal", "m2", 1, 72.00, S, WS, "metal")
add("ME-SS-SHEET-15", "Stainless steel sheet 1.4301 1.5 mm brushed", "metal", "m2", 1, 104.00, S, WS, "metal")
add("ME-STL-SHEET-2", "Steel sheet DC01 2 mm", "metal", "m2", 1, 32.00, S, WS, "metal")
add("ME-ALU-SHEET-2", "Aluminium sheet 2 mm", "metal", "m2", 1, 46.00, S, WS, "metal")
add("ME-ALU-SLOT-40", "Aluminium slot profile 40x40 B-type", "metal", "m", 1, 13.90, S, WO, "metal")
add("ME-ALU-SLOT-30", "Aluminium slot profile 30x30 B-type", "metal", "m", 1, 8.90, S, WO, "metal")
add("ME-ALU-ANG-30", "Aluminium angle 30x30x2 mm", "metal", "m", 1, 3.20, S, WO, "metal")
add("ME-ALU-U-20", "Aluminium U-channel 20x20x2 mm", "metal", "m", 1, 3.60, S, WO, "metal")
add("ME-BRASS-ANG-20", "Brass angle profile 20x20x2 mm", "metal", "m", 1, 18.50, S, WO, "metal")
add("ME-BRASS-FLAT-30", "Brass flat bar 30x3 mm", "metal", "m", 1, 21.00, S, WO, "metal")
add("ME-POWDERCOAT", "Powder coating of steel parts, RAL standard", "metal", "m2", 1, 28.00, X, WS, "none", "subcontracted")
for sz, pk, p in [("3.5x30", 500, 9.90), ("4x40", 500, 14.90), ("5x60", 200, 13.50), ("4x16", 1000, 11.90)]:
    add(f"FA-SCREW-{sz}", f"Wood screw Torx {sz} mm, zinc", "fastener", "pc", pk, p, H, WO, "small_parts", f"pack of {pk}")
add("FA-CHIP-4x30", "Chipboard screw 4x30 mm", "fastener", "pc", 1000, 16.50, H, WO, "small_parts", "pack of 1000")
add("FA-CHIP-4x50", "Chipboard screw 4x50 mm", "fastener", "pc", 500, 14.20, H, WO, "small_parts", "pack of 500")
add("FA-MSCREW-M6", "Machine screw M6x40 with nut, zinc", "fastener", "pc", 100, 12.40, H, WO, "small_parts")
add("FA-MSCREW-M8", "Machine screw M8x60 with nut, zinc", "fastener", "pc", 50, 13.80, H, WO, "small_parts")
add("FA-INSERT-M6", "Threaded insert M6 for wood", "fastener", "pc", 100, 24.90, H, WO, "small_parts")
add("FA-CARRIAGE-M8", "Carriage bolt M8x80 with nut", "fastener", "pc", 50, 15.90, H, WO, "small_parts")
add("FA-DOWEL-8", "Beech dowel 8x40 mm", "fastener", "pc", 1000, 9.80, H, WO, "small_parts")
add("FA-LAMELLO-20", "Lamello biscuit size 20", "fastener", "pc", 1000, 24.00, H, WO, "small_parts")
add("FA-BRACKET-40", "Angle bracket 40x40x40 mm", "fastener", "pc", 50, 11.50, H, WO, "small_parts")
add("FA-BRACKET-60", "Angle bracket 60x60x60 mm reinforced", "fastener", "pc", 25, 13.90, H, WO, "small_parts")
add("FA-PERF-PLATE", "Perforated plate 40x120 mm", "fastener", "pc", 25, 9.50, H, WO, "small_parts")
add("FA-ANCHOR-8", "Wall anchor 8 mm nylon with screw", "fastener", "pc", 100, 12.90, H, WO, "small_parts")
add("FA-ANCHOR-HEAVY", "Heavy-duty frame anchor 10x100", "fastener", "pc", 50, 29.50, H, WO, "small_parts")
add("FA-CONNECTOR-CAM", "Cam lock connector 15 mm with bolt", "fastener", "pc", 100, 18.90, H, WO, "small_parts")
add("FA-GLUE-D3", "Wood glue PVAc D3, 750 g", "adhesive", "pc", 1, 9.90, H, WO, "none")
add("FA-GLUE-D4", "Wood glue D4 water resistant, 750 g", "adhesive", "pc", 1, 14.50, H, WO, "none")
add("FA-ADH-ASSEMBLY", "Assembly adhesive cartridge 290 ml (approx. 12 running m)", "adhesive", "pc", 1, 8.90, H, WO, "none")
add("FA-SILICONE", "Sanitary silicone 310 ml", "adhesive", "pc", 1, 7.80, H, WO, "none")
add("FA-ABRASIVE-P120", "Abrasive disc 150 mm P120", "abrasive", "pc", 50, 21.50, H, WO, "small_parts")
add("FA-ABRASIVE-P180", "Abrasive disc 150 mm P180", "abrasive", "pc", 50, 21.50, H, WO, "small_parts")
add("HW-HINGE-110", "Cup hinge 110 deg soft-close, with plate", "hardware", "pc", 1, 4.90, H, WS, "none")
add("HW-HINGE-165", "Cup hinge 165 deg, with plate", "hardware", "pc", 1, 9.80, H, WS, "none")
add("HW-RUNNER-450", "Full-extension drawer runner 450 mm soft-close, pair", "hardware", "pc", 1, 24.90, H, WS, "none")
add("HW-RUNNER-500", "Full-extension drawer runner 500 mm soft-close, pair", "hardware", "pc", 1, 26.90, H, WS, "none")
add("HW-HANDLE-BAR-160", "Bar handle stainless 160 mm", "hardware", "pc", 1, 5.40, H, WS, "none")
add("HW-HANDLE-RECESS", "Recessed handle aluminium", "hardware", "pc", 1, 7.90, H, WS, "none")
add("HW-PUSH-OPEN", "Push-to-open unit", "hardware", "pc", 1, 6.20, H, WS, "none")
add("HW-SHELF-PIN-5", "Shelf support pin 5 mm nickel", "hardware", "pc", 100, 6.90, H, WO, "small_parts")
add("HW-SHELF-BRACKET", "Concealed shelf bracket 150 mm", "hardware", "pc", 1, 8.90, H, WO, "none")
add("HW-WALL-RAIL", "Steel wall rail 2000 mm for hanging cabinets", "hardware", "pc", 1, 18.50, H, WS, "none")
add("HW-CAB-HANGER", "Cabinet hanger pair, adjustable", "hardware", "pc", 1, 4.60, H, WS, "none")
add("HW-FOOT-LEVEL", "Levelling foot M8, 40 mm plate", "hardware", "pc", 1, 1.90, H, WS, "none")
add("HW-FOOT-PLINTH", "Plinth leg adjustable 100-150 mm", "hardware", "pc", 1, 1.60, H, WS, "none")
add("HW-FOOT-FURN-OAK", "Furniture foot oak tapered 150 mm", "hardware", "pc", 1, 9.90, H, WS, "none")
add("HW-CASTOR-75", "Castor 75 mm swivel with brake", "hardware", "pc", 1, 8.70, H, WS, "none")
add("HW-LOCK-CAM", "Cam lock for drawer or door", "hardware", "pc", 1, 5.90, H, WS, "none")
add("HW-LOCK-GLASS", "Glass door lock for display case", "hardware", "pc", 1, 14.90, H, WS, "none")
add("HW-GLASS-HINGE", "Glass door hinge, pair", "hardware", "pc", 1, 22.00, H, WS, "none")
add("HW-PLINTH-CLIP", "Plinth clip", "hardware", "pc", 50, 9.90, H, WO, "small_parts")
add("FI-HARDWAX-OIL", "Hard-wax oil clear, 2.5 l", "finish", "l", 2.5, 95.00, P, WO, "none", "approx. 50 ml per m2 per coat")
add("FI-LACQUER-PU", "PU lacquer clear matt, 5 l", "finish", "l", 5, 129.00, P, WS, "none")
add("FI-LACQUER-PIG", "Pigmented lacquer RAL, 5 l", "finish", "l", 5, 164.00, P, WS, "none")
add("FI-PRIMER", "Primer for MDF, 5 l", "finish", "l", 5, 74.00, P, WS, "none")
add("FI-WALLPAINT", "Wall paint white interior, 12.5 l", "finish", "l", 12.5, 58.00, P, WO, "none")
add("FI-STAIN", "Water-based stain, 1 l", "finish", "l", 1, 24.00, P, WO, "none")
add("FI-WAX", "Furniture wax, 0.5 l", "finish", "l", 0.5, 16.50, P, WO, "none")
add("FI-METAL-PAINT", "Metal protective paint, 2.5 l", "finish", "l", 2.5, 62.00, P, WO, "none")
add("FI-MASKING", "Masking tape 50 m", "finish", "pc", 1, 4.90, P, WO, "none")
add("EL-LED-PROFILE", "Aluminium LED profile with diffuser, 2 m", "electrical", "m", 2, 18.80, E, WO, "small_parts")
add("EL-LED-PROFILE-REC", "Recessed LED profile, 2 m", "electrical", "m", 2, 24.60, E, WO, "small_parts")
add("EL-LED-STRIP", "LED strip 24 V 3000 K, 5 m reel", "electrical", "m", 5, 39.00, E, WO, "small_parts")
add("EL-LED-STRIP-HI", "LED strip 24 V high output CRI 90, 5 m reel", "electrical", "m", 5, 64.00, E, WO, "small_parts")
add("EL-PSU-60", "LED power supply 24 V 60 W", "electrical", "pc", 1, 29.00, E, WO, "none")
add("EL-PSU-150", "LED power supply 24 V 150 W", "electrical", "pc", 1, 54.00, E, WO, "none")
add("EL-CABLE-NYM", "Cable NYM-J 3x1.5 mm2", "electrical", "m", 50, 42.00, E, WO, "small_parts")
add("EL-CABLE-LV", "Low-voltage cable 2x0.75 mm2", "electrical", "m", 25, 14.50, E, WO, "small_parts")
add("EL-SOCKET-DESK", "Desk socket unit 3x Schuko + 2 USB", "electrical", "pc", 1, 48.00, E, WO, "none")
add("EL-SOCKET-POP", "Pop-up socket unit for worktops", "electrical", "pc", 1, 89.00, E, WO, "none")
add("EL-SWITCH-SENSOR", "Touch dimmer sensor for LED", "electrical", "pc", 1, 19.00, E, WO, "none")
add("EL-SPOT-LED", "LED furniture spot 3 W", "electrical", "pc", 1, 16.50, E, WO, "none")
add("GL-FLOAT-4", "Float glass 4 mm cut to size", "glass", "m2", 1, 39.00, G, WS, "none")
add("GL-FLOAT-6", "Float glass 6 mm cut to size", "glass", "m2", 1, 52.00, G, WS, "none")
add("GL-ESG-6", "Toughened safety glass 6 mm, polished edges", "glass", "m2", 1, 98.00, G, WS, "none", "lead time 2 weeks")
add("GL-ESG-8", "Toughened safety glass 8 mm, polished edges", "glass", "m2", 1, 124.00, G, WS, "none")
add("GL-VSG-88", "Laminated safety glass 8.8 mm", "glass", "m2", 1, 168.00, G, WS, "none")
add("GL-MIRROR-4", "Mirror 4 mm cut to size", "glass", "m2", 1, 58.00, G, WS, "none")
add("GL-ACRYLIC-5", "Acrylic sheet clear 5 mm", "glass", "m2", 1, 74.00, G, WO, "sheet")
add("GL-ACRYLIC-OPAL-3", "Acrylic sheet opal 3 mm", "glass", "m2", 1, 52.00, G, WO, "sheet")
add("OT-UPHOLSTERY-FOAM", "Upholstery foam 40 mm RG35", "upholstery", "m2", 1, 32.00, H, WO, "sheet", "rough value")
add("OT-UPHOLSTERY-FABRIC", "Upholstery fabric contract grade", "upholstery", "m", 1, 38.00, H, WO, "sheet", "rough value")
add("OT-FELT-PAD", "Felt pad 25 mm", "hardware", "pc", 100, 6.50, H, WO, "small_parts")
add("OT-CORK-4", "Cork sheet 4 mm", "sheet", "m2", 1, 18.00, H, WO, "sheet")
add("OT-LINOLEUM-25", "Furniture linoleum 2.5 mm", "sheet", "m2", 1, 49.00, T, WS, "sheet")
add("OT-PROTECT-FILM", "Floor protection film, 50 m2 roll", "consumable", "pc", 1, 27.00, H, WO, "none")
add("SV-TRANSPORT", "Transport van with driver, per trip within 50 km", "service", "pc", 1, 180.00, X, WS, "none")
add("SV-TRANSPORT-TRUCK", "Transport 7.5 t truck with driver, per day", "service", "pc", 1, 690.00, X, WS, "none")
add("SV-DISPOSAL", "Disposal of offcuts and packaging, per m3", "service", "m3", 1, 85.00, X, WS, "none")
add("SV-SCAFFOLD", "Mobile scaffold rental, per week", "service", "pc", 1, 240.00, X, WS, "none")
add("SV-LIFT", "Scissor lift rental, per day", "service", "pc", 1, 210.00, X, WS, "none")
add("SV-ELECTRICIAN", "Electrical subcontractor connection, lump sum per circuit", "service", "pc", 1, 320.00, X, WS, "none")
add("SV-CNC", "CNC nesting service, per sheet", "service", "pc", 1, 38.00, X, WS, "none")
add("SV-GLASS-INSTALL", "Glass installer, per visit", "service", "pc", 1, 260.00, G, WS, "none")
rows.append(["GL-CURVED-6", "Curved toughened glass 6 mm", "glass", "m2", "1", "410.00", G, "2025-11-10", WS, "false", "none", "stale price, re-quote"])

HEADER = "material_id,name_en,category,unit,pack_size,price_net,supplier,price_date,price_source,verified,waste_class,notes"
ids = [r[0] for r in rows]
assert len(ids) == len(set(ids))
out = Path(__file__).resolve().parents[1] / "data" / "seed" / "materials.csv"
with out.open("w", newline="", encoding="utf-8") as fh:
    writer = csv.writer(fh)
    writer.writerow(HEADER.split(","))
    writer.writerows(rows)
print(f"{len(rows)} materials written")  # noqa: T201
