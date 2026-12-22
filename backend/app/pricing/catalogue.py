"""Materials catalogue, labour rates and policy settings loaded from seed or intake files."""

import csv
import json
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from app.paths import SEED_DIR
from app.pricing.money import D, unit4


@dataclass(frozen=True)
class Material:
    material_id: str
    name_en: str
    category: str
    unit: str
    pack_size: Decimal
    price_net: Decimal
    supplier: str
    price_date: date
    price_source: str
    verified: bool
    waste_class: str
    notes: str = ""

    @property
    def unit_cost(self) -> Decimal:
        """Net cost per calculation unit (DECISIONS D4)."""
        return unit4(self.price_net / self.pack_size)

    def age_days(self, today: date) -> int:
        return (today - self.price_date).days


@dataclass(frozen=True)
class LabourRate:
    rate_id: str
    role: str
    rate_per_hour_net: Decimal


@dataclass(frozen=True)
class Policy:
    waste_by_class: dict[str, Decimal]
    setup_policy_id: str
    setup_hours: Decimal
    setup_rate_id: str
    setup_machine_hours: Decimal
    overhead: Decimal
    risk_profit: Decimal
    min_margin_warning: Decimal
    min_project_value: Decimal
    deposit_percent: Decimal
    revision_allowance: Decimal
    revision_pause_threshold: Decimal
    price_freshness_days: int
    vat_rate: Decimal
    quote_validity_days: int
    payment_terms_days: int
    override_reason_threshold: Decimal
    confidence_threshold: Decimal
    service_postcode_prefixes: tuple[str, ...]
    raw: dict[str, Any] = field(default_factory=dict, compare=False)

    @property
    def markup(self) -> Decimal:
        """Single sell factor on direct cost (DECISIONS D3)."""
        return (1 + self.overhead) * (1 + self.risk_profit)


MATERIAL_FIELDS = [
    "material_id",
    "name_en",
    "category",
    "unit",
    "pack_size",
    "price_net",
    "supplier",
    "price_date",
    "price_source",
    "verified",
    "waste_class",
    "notes",
]


def material_from_row(row: dict[str, str]) -> Material:
    return Material(
        material_id=row["material_id"],
        name_en=row["name_en"],
        category=row["category"],
        unit=row["unit"],
        pack_size=D(row["pack_size"]),
        price_net=D(row["price_net"]),
        supplier=row["supplier"],
        price_date=date.fromisoformat(row["price_date"]),
        price_source=row["price_source"],
        verified=str(row["verified"]).strip().lower() == "true",
        waste_class=row["waste_class"],
        notes=row.get("notes", "") or "",
    )


def load_materials(path: Path = SEED_DIR / "materials.csv") -> dict[str, Material]:
    with path.open(newline="", encoding="utf-8") as fh:
        return {r["material_id"]: material_from_row(r) for r in csv.DictReader(fh)}


def load_labour(path: Path = SEED_DIR / "labour_rates.csv") -> dict[str, LabourRate]:
    with path.open(newline="", encoding="utf-8") as fh:
        return {
            row["rate_id"]: LabourRate(row["rate_id"], row["role"], D(row["rate_per_hour_net"]))
            for row in csv.DictReader(fh)
        }


def load_settings(path: Path = SEED_DIR / "settings.json") -> dict[str, Any]:
    raw: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return raw


def load_policy(path: Path = SEED_DIR / "settings.json") -> Policy:
    return policy_from_dict(load_settings(path))


def policy_from_dict(raw: dict[str, Any]) -> Policy:
    setup = raw["workshop_setup"]
    return Policy(
        waste_by_class={k: D(v) for k, v in raw["waste_by_class"].items()},
        setup_policy_id=setup["policy_id"],
        setup_hours=D(setup["hours"]),
        setup_rate_id=setup["rate_id"],
        setup_machine_hours=D(setup["machine_hours"]),
        overhead=D(raw["overhead_surcharge"]),
        risk_profit=D(raw["risk_profit_surcharge"]),
        min_margin_warning=D(raw["min_margin_warning"]),
        min_project_value=D(raw["min_project_value"]),
        deposit_percent=D(raw["deposit_percent"]),
        revision_allowance=D(raw["revision_allowance"]),
        revision_pause_threshold=D(raw["revision_pause_threshold"]),
        price_freshness_days=int(raw["price_freshness_days"]),
        vat_rate=D(raw["vat_rate"]),
        quote_validity_days=int(raw["quote_validity_days"]),
        payment_terms_days=int(raw["payment_terms_days"]),
        override_reason_threshold=D(raw["override_reason_threshold"]),
        confidence_threshold=D(raw["confidence_threshold"]),
        service_postcode_prefixes=tuple(raw["service_postcode_prefixes"]),
        raw=raw,
    )
