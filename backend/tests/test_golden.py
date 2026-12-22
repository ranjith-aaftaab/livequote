"""T18: 'Table 160 x 80 x 75 cm, oak glued panel 27 mm, steel base, hard-wax oil', by hand.

Markup = (1 + 0.15 overhead) x (1 + 0.15 risk and profit) = 1.3225.
Each line: quantity rounded to 0.001 half up, unit price = unit cost x 1.3225 rounded to cents,
line total = quantity x unit price rounded to cents.
"""

from app.pricing.engine import PricingContext, classify
from app.pricing.lines import ItemClass
from app.pricing.money import D
from app.pricing.quote import totals
from tests.conftest import GOLDEN_TABLE, item

EXPECTED = [
    # top: 1600 x 800 mm = 1.28 m2; solid timber waste 8 %: 1.28 x 1.08 = 1.3824 -> 1.382 m2
    # SW-OAK-GP-27 112.00 per m2 x 1.3225 = 148.12; 1.382 x 148.12 = 204.70184 -> 204.70
    ("1.1", D("1.382"), D("148.12"), D("204.70")),
    # steel frame: legs 4 x (750 - 27) = 2892 mm, rails 2 x 1500 + 2 x 700 = 4400 mm -> 7.292 m
    # metal waste 5 %: 7.292 x 1.05 = 7.6566 -> 7.657 m; 6.40 x 1.3225 = 8.464 -> 8.46
    # 7.657 x 8.46 = 64.77822 -> 64.78
    ("1.2", D("7.657"), D("8.46"), D("64.78")),
    # powder coating: 7.292 m x 0.16 m2/m = 1.16672 -> 1.167 m2; 28.00 x 1.3225 = 37.03
    # 1.167 x 37.03 = 43.21401 -> 43.21
    ("1.3", D("1.167"), D("37.03"), D("43.21")),
    # screws: 8 x 1.05 = 8.4 -> 9 pc (round up); 14.90 / 500 = 0.0298; x 1.3225 = 0.0394 -> 0.04
    ("1.4", D("9"), D("0.04"), D("0.36")),
    # levelling feet: 4 pc; 1.90 x 1.3225 = 2.51275 -> 2.51; 4 x 2.51 = 10.04
    ("1.5", D("4"), D("2.51"), D("10.04")),
    # oil: surface 2 x 1.28 + 2 x (1600 + 800) x 27 / 1e6 = 2.56 + 0.1296 = 2.6896 m2
    # 2.6896 x 0.05 l x 2 coats = 0.26896 -> 0.269 l; 95.00 / 2.5 l = 38.00; x 1.3225 = 50.255
    # -> 50.26; 0.269 x 50.26 = 13.51994 -> 13.52
    ("1.6", D("0.269"), D("50.26"), D("13.52")),
    # labour cut: 45 + 30 x 1.28 = 83.4 min -> 1.39 h; 58.00 x 1.3225 = 76.705 -> 76.71
    # 1.39 x 76.71 = 106.6269 -> 106.63
    ("1.7", D("1.39"), D("76.71"), D("106.63")),
    # machine: 30 min = 0.50 h; 35.00 x 1.3225 = 46.2875 -> 46.29; 0.5 x 46.29 = 23.145 -> 23.15
    ("1.8", D("0.50"), D("46.29"), D("23.15")),
    # steel frame fabrication: 120 min = 2.00 h; 2 x 76.71 = 153.42
    ("1.9", D("2.00"), D("76.71"), D("153.42")),
    # finish: 20 x 2.56 = 51.2 min -> 0.85 h; 0.85 x 76.71 = 65.2035 -> 65.20
    ("1.10", D("0.85"), D("76.71"), D("65.20")),
    # assembly fitter: 30 min = 0.50 h; 52.00 x 1.3225 = 68.77; 0.5 x 68.77 = 34.385 -> 34.39
    ("1.11", D("0.50"), D("68.77"), D("34.39")),
]
# Net is the sum of the line totals: materials 204.70 + 64.78 + 43.21 + 0.36 + 10.04
# + 13.52 = 336.61, labour 106.63 + 23.15 + 153.42 + 65.20 + 34.39 = 382.79, net 719.40.
# VAT 19 %: 719.40 x 0.19 = 136.686 -> 136.69; gross 856.09.
EXPECTED_NET, EXPECTED_VAT, EXPECTED_GROSS = D("719.40"), D("136.69"), D("856.09")


def test_t18_golden_table_to_the_cent(ctx: PricingContext) -> None:
    priced = classify(item("1", "table", **GOLDEN_TABLE), ctx)
    assert priced.classification.item_class is ItemClass.GREEN
    got = [(ln.line_id, ln.qty, ln.unit_price, ln.total) for ln in priced.lines]
    assert got == EXPECTED
    t = totals(priced.lines, ctx.policy)
    assert (t.net, t.vat, t.gross) == (EXPECTED_NET, EXPECTED_VAT, EXPECTED_GROSS)
    assert sum(e[3] for e in EXPECTED) == EXPECTED_NET
