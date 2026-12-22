"""Meeting transcripts: parse .vtt/.srt/.txt, map speakers, resolve customer changes of mind."""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

from app.llm.schemas import Requirement


class Role(StrEnum):
    CUSTOMER = "Customer"
    FIRM = "Firm"


@dataclass(frozen=True)
class Segment:
    start: str
    speaker: str
    text: str


_TIME = r"(?:\d{1,2}:)?\d{2}:\d{2}[.,]\d{3}"
_CUE = re.compile(rf"^({_TIME})\s*-->\s*({_TIME})")
_VOICE = re.compile(r"^<v\s+([^>]+)>(.*?)(?:</v>)?$")
_TXT = re.compile(r"^\[?(\d{1,2}:\d{2}(?::\d{2})?)\]?\s+([^:]{1,60}):\s*(.+)$")
_SPEAKER = re.compile(r"^([^:]{1,60}):\s*(.+)$")


def parse_transcript(raw: str) -> list[Segment]:
    lines = [ln.strip("\ufeff").rstrip() for ln in raw.splitlines()]
    if any(_CUE.match(ln.strip()) for ln in lines):
        return _parse_cues(lines)
    segments = []
    for ln in lines:
        m = _TXT.match(ln.strip())
        if m:
            segments.append(Segment(m.group(1), m.group(2).strip(), m.group(3).strip()))
    return segments


def _parse_cues(lines: Sequence[str]) -> list[Segment]:
    segments: list[Segment] = []
    start: str | None = None
    for ln in (x.strip() for x in lines):
        cue = _CUE.match(ln)
        if cue:
            start = cue.group(1).replace(",", ".")
            continue
        if start is None or not ln or ln.isdigit() or ln == "WEBVTT":
            continue
        voice = _VOICE.match(ln) or _SPEAKER.match(ln)
        speaker, text = (
            (voice.group(1).strip(), voice.group(2).strip()) if voice else ("Unknown", ln)
        )
        segments.append(Segment(start, speaker, text))
        start = None
    return segments


def speakers(segments: Sequence[Segment]) -> list[str]:
    return list(dict.fromkeys(s.speaker for s in segments))


def speaker_labels(segments: Sequence[Segment], roles: Mapping[str, Role]) -> dict[str, str]:
    counters: dict[Role, int] = {}
    labels: dict[str, str] = {}
    for name in speakers(segments):
        role = roles.get(name, Role.FIRM)
        counters[role] = counters.get(role, 0) + 1
        labels[name] = f"{role.value} {counters[role]}"
    return labels


def render(segments: Sequence[Segment], roles: Mapping[str, Role]) -> str:
    """Text given to the LLM after redaction. Real speaker names are replaced by roles."""
    labels = speaker_labels(segments, roles)
    return "\n".join(f"[{s.start}] {labels[s.speaker]}: {s.text}" for s in segments)


@dataclass(frozen=True)
class ResolvedRequirement:
    requirement: Requirement
    authoritative: bool
    customer_changed_mind: bool


def resolve_changes_of_mind(requirements: Sequence[Requirement]) -> list[ResolvedRequirement]:
    """Later customer statements on the same key override earlier ones; both stay visible."""
    ordered = sorted(enumerate(requirements), key=lambda p: (p[1].timestamp, p[0]))
    last_customer: dict[str, int] = {}
    counts: dict[str, int] = {}
    for idx, req in ordered:
        if req.speaker.startswith(Role.CUSTOMER.value):
            last_customer[req.key] = idx
            counts[req.key] = counts.get(req.key, 0) + 1
    return [
        ResolvedRequirement(req, last_customer.get(req.key, idx) == idx, counts.get(req.key, 0) > 1)
        for idx, req in ordered
    ]
