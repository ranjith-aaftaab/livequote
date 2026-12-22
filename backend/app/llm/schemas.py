"""Every schema the LLM may return. None of them may carry money (guardrail 1, test T15)."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ExtractedItem(Strict):
    description: str
    template_id: str | None
    params: dict[str, str] = Field(default_factory=dict)
    quantity: int = Field(default=1, ge=1, le=500)
    confidence: float = Field(ge=0, le=1)
    custom: bool = False
    evidence: str


class EnquiryExtraction(Strict):
    items: list[ExtractedItem]
    postcode: str | None = None
    requested_start: str | None = None
    open_questions: list[str] = Field(default_factory=list)


class Kind(StrEnum):
    WISH = "wish"
    COMMITMENT = "commitment"


class Requirement(Strict):
    key: str = Field(description="stable id such as counter.top_material")
    text: str
    item: ExtractedItem | None = None
    kind: Kind
    speaker: str
    timestamp: str
    quote: str = Field(description="verbatim passage from the transcript")


class TranscriptExtraction(Strict):
    requirements: list[Requirement]
    decisions: list[str] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)
    budget_mentions: list[str] = Field(default_factory=list, description="verbatim quotes only")
    deadline_mentions: list[str] = Field(default_factory=list)


class ChangeAction(StrEnum):
    ADD = "add"
    REPLACE_MATERIAL = "replace_material"
    REMOVE = "remove"
    MOVE = "move"
    OTHER = "other"


class ChangeIntent(Strict):
    action: ChangeAction
    target_hint: str | None = Field(default=None, description="words naming an existing item")
    item: ExtractedItem | None = None
    new_material: str | None = None
    evidence: str


class ChangeExtraction(Strict):
    changes: list[ChangeIntent]


LLM_OUTPUT_MODELS: tuple[type[BaseModel], ...] = (
    EnquiryExtraction,
    TranscriptExtraction,
    ChangeExtraction,
)
