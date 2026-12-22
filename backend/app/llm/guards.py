"""Static guard: walk every LLM output model and reject anything that could carry money."""

import re
from decimal import Decimal
from typing import Any, get_args

from pydantic import BaseModel

MONEY_NAME = re.compile(
    r"price|cost|amount|total|discount|tax|vat|fee|eur|euro|sum|rate|charge|net|gross",
    re.IGNORECASE,
)


def _nested_models(annotation: Any) -> list[type[BaseModel]]:
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return [annotation]
    return [m for arg in get_args(annotation) for m in _nested_models(arg)]


def _uses_decimal(annotation: Any) -> bool:
    if annotation is Decimal:
        return True
    return any(_uses_decimal(a) for a in get_args(annotation))


def money_fields(model: type[BaseModel], seen: set[type[BaseModel]] | None = None) -> list[str]:
    seen = seen if seen is not None else set()
    if model in seen:
        return []
    seen.add(model)
    found: list[str] = []
    for name, info in model.model_fields.items():
        if MONEY_NAME.search(name) or _uses_decimal(info.annotation):
            found.append(f"{model.__name__}.{name}")
        for nested in _nested_models(info.annotation):
            found += money_fields(nested, seen)
    return found
