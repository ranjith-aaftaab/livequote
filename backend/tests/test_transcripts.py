"""T5, T24-T26: meeting transcripts with verbatim evidence and pseudonymisation."""

import json

from app.domain.intake import import_transcript
from app.domain.transcripts import Role, parse_transcript, render, speakers
from app.llm.client import LLM
from app.llm.redaction import Redactor
from app.paths import SEED_DIR

RAW = (SEED_DIR / "transcripts" / "cafe_lindner.vtt").read_text(encoding="utf-8")
ROLES = {"Anna Lindner": Role.CUSTOMER, "Markus Weber": Role.FIRM}


def req(key: str, quote: str, ts: str, template: str = "shelf") -> dict[str, object]:
    return {
        "key": key,
        "text": quote,
        "kind": "commitment",
        "speaker": "Customer 1",
        "timestamp": ts,
        "quote": quote,
        "item": {
            "description": key,
            "template_id": template,
            "params": {},
            "quantity": 1,
            "confidence": 0.9,
            "evidence": quote,
        },
    }


SIX = "Six shelving units, each one metre wide"
EIGHT = "Actually, make it eight shelving units, not six."
FABRICATED = "We want a walnut bar with brass footrail."
EXTRACTION = {
    "requirements": [
        req("shelf.quantity", SIX, "00:00:28.500"),
        req("shelf.quantity", EIGHT, "00:00:52.500"),
        req("bar", FABRICATED, "00:00:40.000", template="counter"),
        req(
            "counter",
            "We need a sales counter, about 3.6 metres long,   70 deep and 1.05 high.",
            "00:00:09.500",
            template="counter",
        ),
    ],
    "open_questions": ["What is the exact size of the second display case?"],
}


def _llm() -> LLM:
    return LLM(Redactor(), transport=lambda _s, _u, _schema: json.dumps(EXTRACTION))


def test_parse_vtt_speakers_and_times() -> None:
    segments = parse_transcript(RAW)
    assert speakers(segments) == ["Markus Weber", "Anna Lindner"]
    assert segments[1].start == "00:00:09.500"
    assert len(segments) == 9


def test_parse_plain_text_and_srt() -> None:
    txt = "[00:12] Anna Lindner: we need a counter\n[00:20] Markus Weber: noted"
    assert [s.speaker for s in parse_transcript(txt)] == ["Anna Lindner", "Markus Weber"]
    srt = "1\n00:00:01,000 --> 00:00:03,000\nAnna Lindner: a counter please\n"
    seg = parse_transcript(srt)[0]
    assert (seg.start, seg.speaker, seg.text) == (
        "00:00:01.000",
        "Anna Lindner",
        "a counter please",
    )


def test_t24_fabricated_quotes_discarded() -> None:
    result = import_transcript(RAW, ROLES, _llm())
    kept = [r.requirement.quote for r in result.requirements]
    assert FABRICATED not in kept
    assert [d.quote for d in result.discarded] == [FABRICATED]
    assert len(kept) == 3  # extra whitespace in the counter quote is tolerated


def test_t25_change_of_mind_later_statement_wins() -> None:
    result = import_transcript(RAW, ROLES, _llm())
    shelf = [r for r in result.requirements if r.requirement.key == "shelf.quantity"]
    assert [(r.requirement.quote, r.authoritative, r.customer_changed_mind) for r in shelf] == [
        (SIX, False, True),
        (EIGHT, True, True),
    ]


def test_t26_speaker_and_customer_names_pseudonymised() -> None:
    llm = _llm()
    import_transcript(RAW, ROLES, llm)
    sent = llm.log.requests[0]
    for secret in ("Anna", "Lindner", "Markus", "Weber", "Königstraße", "markus.weber@", "5551234"):
        assert secret not in sent, secret
    assert "Customer 1:" in sent and "Firm 1:" in sent


def test_t5_german_and_english_give_same_structure() -> None:
    de = "[00:05] Anna Lindner: Wir brauchen eine Theke, 3,6 Meter lang\n[00:09] Markus Weber: Gut"
    en = "[00:05] Anna Lindner: We need a counter, 3.6 metres long\n[00:09] Markus Weber: Fine"
    assert [(s.start, s.speaker) for s in parse_transcript(de)] == [
        (s.start, s.speaker) for s in parse_transcript(en)
    ]
    assert render(parse_transcript(de), ROLES).startswith("[00:05] Customer 1:")
