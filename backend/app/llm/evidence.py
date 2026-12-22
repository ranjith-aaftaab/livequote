"""Guardrail 10: every extracted requirement must quote the transcript verbatim."""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from app.llm.schemas import Requirement

_WS = re.compile(r"\s+")


def normalise(text: str) -> str:
    return _WS.sub(" ", text).strip()


def is_verbatim(quote: str, source: str) -> bool:
    q = normalise(quote)
    return bool(q) and q in normalise(source)


@dataclass(frozen=True)
class EvidenceResult:
    kept: tuple[Requirement, ...]
    discarded: tuple[Requirement, ...]


def check_evidence(requirements: Sequence[Requirement], source: str) -> EvidenceResult:
    kept = tuple(r for r in requirements if is_verbatim(r.quote, source))
    discarded = tuple(r for r in requirements if not is_verbatim(r.quote, source))
    return EvidenceResult(kept, discarded)
