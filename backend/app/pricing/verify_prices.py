"""List the 15 materials the team must check against public shop pages before presenting."""

from app.pricing.catalogue import load_materials

TO_VERIFY = (
    "SW-OAK-GP-27",
    "SW-BEECH-GP-27",
    "SH-VEN-OAK-19",
    "SH-CHIP-MEL-19",
    "SH-MDF-LAQ-19",
    "SH-BIRCH-18",
    "SH-PB-WORKTOP-38-OAK",
    "SH-WORKTOP-OAK-40",
    "ME-STL-SQ-40x40x2",
    "FA-SCREW-4x40",
    "HW-HINGE-110",
    "HW-RUNNER-500",
    "FI-HARDWAX-OIL",
    "GL-ESG-6",
    "EL-LED-STRIP",
)


def main() -> None:
    catalogue = load_materials()
    print("Check each price on a public shop page, then set verified=true and price_source:")
    for mid in TO_VERIFY:
        m = catalogue[mid]
        state = "verified" if m.verified else "indicative"
        print(
            f"  {mid:<22} {m.name_en:<55} {m.price_net:>8} EUR per {m.pack_size} {m.unit} "
            f"({state}, {m.price_date})"
        )


if __name__ == "__main__":
    main()
