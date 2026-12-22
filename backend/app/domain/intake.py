"""PARSE for meeting transcripts.

Pseudonymise, extract, verify verbatim evidence, resolve customer changes of mind.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from app.domain.transcripts import (
    ResolvedRequirement,
    Role,
    parse_transcript,
    render,
    resolve_changes_of_mind,
    speakers,
)
from app.llm.client import LLM
from app.llm.evidence import check_evidence
from app.llm.schemas import Requirement, TranscriptExtraction

TRANSCRIPT_PROMPT = (
    "Extract the customer's requirements from this meeting. For each requirement give a stable "
    "key, the item with parameters in mm, whether it is a wish or a commitment, the speaker "
    "label, the timestamp and a verbatim quote copied exactly from the transcript."
)


@dataclass(frozen=True)
class TranscriptResult:
    rendered: str
    requirements: tuple[ResolvedRequirement, ...]
    discarded: tuple[Requirement, ...]
    open_questions: tuple[str, ...]
    budget_mentions: tuple[str, ...]
    deadline_mentions: tuple[str, ...]


def import_transcript(raw: str, roles: Mapping[str, Role], llm: LLM) -> TranscriptResult:
    segments = parse_transcript(raw)
    llm.redactor.add_names(speakers(segments))
    rendered = render(segments, roles)
    extraction = llm.call(TranscriptExtraction, TRANSCRIPT_PROMPT, rendered)
    evidence = check_evidence(extraction.requirements, rendered)
    return TranscriptResult(
        rendered,
        tuple(resolve_changes_of_mind(evidence.kept)),
        evidence.discarded,
        tuple(extraction.open_questions),
        tuple(extraction.budget_mentions),
        tuple(extraction.deadline_mentions),
    )
