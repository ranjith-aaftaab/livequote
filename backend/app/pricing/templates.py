"""Parametric templates: data files that describe how an object becomes a bill of materials."""

from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field

from app.paths import SEED_DIR


class ParamSpec(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    unit: str | None = None
    min: Decimal | None = None
    max: Decimal | None = None
    choices: tuple[str, ...] | None = None
    default: str | None = None


class MaterialSlot(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    key: tuple[str, ...]
    map: dict[str, str]


class Rule(BaseModel):
    """One BOM or labour rule."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    id: str
    label: str
    qty: str | None = None
    minutes: str | None = None
    unit: str | None = None
    material: str | None = None
    slot: str | None = None
    role: str | None = None
    phase: str | None = None
    module: str | None = None
    when: dict[str, str] = Field(default_factory=dict)
    unless: dict[str, str] = Field(default_factory=dict)
    when_positive: str | None = None


class Template(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    template_id: str
    name: str
    formula_version: str
    size: str
    synonyms: tuple[str, ...]
    required: dict[str, ParamSpec]
    optional: dict[str, ParamSpec] = Field(default_factory=dict)
    material_slots: dict[str, MaterialSlot] = Field(default_factory=dict)
    bom: tuple[Rule, ...]
    labour: tuple[Rule, ...]
    modules: dict[str, dict[str, Any]] = Field(default_factory=dict)
    manual_confirmation: str | None = None

    @property
    def source_ref(self) -> str:
        return f"{self.template_id}@{self.formula_version}"


def load_templates(directory: Path = SEED_DIR / "templates") -> dict[str, Template]:
    templates: dict[str, Template] = {}
    for path in sorted(directory.glob("*.yaml")):
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        for spec in [*raw.get("required", {}).values(), *raw.get("optional", {}).values()]:
            if "choices" in spec:
                spec["choices"] = [str(c) for c in spec["choices"]]
            if "default" in spec:
                spec["default"] = str(spec["default"])
        for rule in [*raw["bom"], *raw["labour"]]:
            for key in ("when", "unless"):
                if key in rule:
                    rule[key] = {k: str(v) for k, v in rule[key].items()}
        template = Template.model_validate(raw)
        templates[template.template_id] = template
    return templates


def match_template(text: str, templates: dict[str, Template]) -> str | None:
    """Longest synonym found as whole words wins. Deterministic fallback without an LLM."""
    lowered = f" {' '.join(text.lower().replace(',', ' ').replace('.', ' ').split())} "
    best: tuple[int, str] | None = None
    for template in templates.values():
        for synonym in template.synonyms:
            if f" {synonym} " in lowered and (best is None or len(synonym) > best[0]):
                best = (len(synonym), template.template_id)
    return best[1] if best else None
