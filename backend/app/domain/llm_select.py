"""Choose how language is understood: recorded fixture, live LLM, or deterministic rules."""

import os
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TypeVar

from pydantic import BaseModel

from app.llm.client import LLM, LLMError
from app.llm.redaction import Redactor
from app.paths import demo_mode

T = TypeVar("T", bound=BaseModel)


@dataclass
class Understanding:
    """What was used, plus guardrail counters for the Proof page."""

    source: str = "rules"
    note: str = ""
    redacted: int = 0
    schema_rejections: int = 0
    llm_requests: list[str] = field(default_factory=list)


def live_llm_available() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY")) and bool(os.environ.get("CLAUDE_MODEL"))


def understand(
    schema: type[T], prompt: str, payload: str, names: list[str], rules: Callable[[], T]
) -> tuple[T, Understanding]:
    """Fixture in demo mode, live LLM when configured, otherwise the rule extractor."""
    info = Understanding()
    redactor = Redactor()
    redactor.add_names(names)
    record = os.environ.get("DEMO_RECORD", "false").lower() == "true"
    llm: LLM | None = None
    if demo_mode() and not record:
        llm = LLM(redactor, replay=True)
    elif live_llm_available():
        llm = LLM(redactor, record=record)
    if llm is not None:
        try:
            result = llm.call(schema, prompt, payload)
            info.source = "fixture" if llm.replay else "llm"
            info.redacted = redactor.count
            info.schema_rejections = llm.log.rejections
            info.llm_requests = llm.log.requests
            return result, info
        except LLMError as exc:
            info.note = str(exc)
            info.schema_rejections = llm.log.rejections
            info.redacted = redactor.count
    info.source = "rules"
    return rules(), info
