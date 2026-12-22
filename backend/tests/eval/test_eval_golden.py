"""Section 9.2 gate: at least 40 labelled items, zero false greens, no fabricated evidence."""

from app.eval.runner import run


def test_golden_set_has_no_false_greens() -> None:
    report = run()
    assert report["golden_items"] >= 40
    assert report["enquiries"]["false_green"] == 0
    assert report["enquiries"]["green_with_wrong_params"] == 0
    assert report["evidence"]["fabricated_accepted"] == 0
