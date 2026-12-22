"""Deterministic extraction without an LLM: dimensions, materials, quantities and change intents.

Used when no API key is configured, as the offline demo path and as the evaluation baseline.
It produces the same schemas as the LLM, so the same guards and classification apply.
"""

import re
from collections.abc import Mapping, Sequence
from typing import Any

from app.llm.schemas import (
    ChangeAction,
    ChangeExtraction,
    ChangeIntent,
    EnquiryExtraction,
    ExtractedItem,
)
from app.pricing.templates import Template, match_template

NUMBER_WORDS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "a": 1,
    "an": 1,
    "ein": 1,
    "eine": 1,
    "einen": 1,
    "zwei": 2,
    "drei": 3,
    "vier": 4,
    "fünf": 5,
    "sechs": 6,
    "sieben": 7,
    "acht": 8,
    "neun": 9,
    "zehn": 10,
}
DIM_ORDER = {
    "table": ("length", "width", "height"),
    "counter": ("length", "depth", "height"),
    "shelf": ("width", "height", "depth"),
    "cabinet": ("width", "height", "depth"),
    "wall_panel": ("width", "height"),
    "platform": ("length", "width", "height"),
    "display_case": ("width", "height", "depth"),
}
NAMED_DIM = {
    "long": "length",
    "lang": "length",
    "length": "length",
    "deep": "depth",
    "tief": "depth",
    "high": "height",
    "hoch": "height",
    "tall": "height",
    "height": "height",
    "wide": "width",
    "breit": "width",
}
ALIASES: dict[str, tuple[str, ...]] = {
    "oak": ("oak", "eiche"),
    "beech": ("beech", "buche"),
    "ash": ("ash", "esche"),
    "steel": ("steel", "stahl", "metal frame"),
    "timber": ("timber base", "wooden base", "wood base", "holzgestell"),
    "hard_wax_oil": ("hard-wax oil", "hard wax oil", "oiled", "oil", "geölt", "geoelt"),
    "lacquer": ("lacquered top", "lacquer finish", "lackiert"),
    "oak_veneer": ("oak veneer", "oak-veneered", "eiche furniert", "furniert eiche"),
    "walnut_veneer": ("walnut veneer", "walnut", "nussbaum"),
    "solid_oak": ("solid oak", "eiche massiv", "massive oak", "oak worktop"),
    "laminate_oak": ("oak laminate", "laminate oak", "oak decor laminate"),
    "laminate_white": ("white laminate", "laminate white"),
    "melamine_white": ("white melamine", "melamine white", "in white", "white"),
    "melamine_oak": ("oak decor", "melamine oak"),
    "mdf_lacquer": ("lacquered mdf", "mdf lacquer", "mdf lackiert", "lacquered"),
    "hpl_compact": ("hpl compact", "compact hpl", "hpl"),
    "birch_plywood": ("birch plywood", "birch", "birke"),
    "linoleum": ("linoleum",),
    "abs_white": ("white edge", "abs edge"),
    "solid_oak_edge": ("solid oak edge",),
}
MATERIAL_FALLBACK = {
    "oak": ("solid_oak", "oak_veneer", "oak"),
    "walnut": ("walnut_veneer",),
    "white": ("laminate_white", "melamine_white"),
    "beech": ("beech",),
    "birch": ("birch_plywood",),
    "laminate": ("laminate_oak",),
    "eiche": ("solid_oak", "oak"),
}
_NUM = r"\d+(?:\.\d+)?"
_UNIT = r"(mm|cm|metres|meters|metre|meter|m)(?![a-z0-9²])"
_TRIPLE = re.compile(
    rf"({_NUM})\s*(?:{_UNIT})?\s*(?:x|\u00d7|by)\s*({_NUM})\s*(?:{_UNIT})?"
    rf"(?:\s*(?:x|\u00d7|by)\s*({_NUM}))?\s*(?:{_UNIT})?"
)
_NAMED = re.compile(rf"({_NUM})\s*(?:{_UNIT})?\s*({'|'.join(NAMED_DIM)})\b")
_AREA = re.compile(rf"({_NUM})\s*(?:m2|m²|sqm|qm|square met(?:re|er)s?)")
_THICK = re.compile(r"\b(19|27|40)\s*mm\b")
_COUNT_OF = re.compile(
    r"\b(\d+|" + "|".join(NUMBER_WORDS) + r")\s+(shelves|doors|coats|böden|türen)"
)
_CUSTOM = ("custom", "maßanfertigung", "bespoke", "curved")


_DIGIT_WORDS = {
    k: v for k, v in NUMBER_WORDS.items() if k not in ("a", "an", "ein", "eine", "einen")
}
_WORD_RE = re.compile(r"\b(" + "|".join(_DIGIT_WORDS) + r")\b")


def normalise(text: str) -> str:
    """Lower case, decimal commas to points, number words to digits, single spaces."""
    text = re.sub(r"(\d),(\d)", r"\1.\2", text.lower())
    text = _WORD_RE.sub(lambda m: str(_DIGIT_WORDS[m.group(1)]), text)
    return " ".join(text.split())


def split_clauses(text: str, on_commas: bool = False) -> list[str]:
    pattern = r"(?<!\d)\.(?!\d)|[;\n!?]" + (r"|,| and | und |\bthen\b" if on_commas else "")
    return [c.strip() for c in re.split(pattern, text) if c and c.strip()]


def _to_mm(value: str, unit: str | None) -> str:
    number = float(value)
    if unit in ("mm",):
        mm = number
    elif unit == "cm":
        mm = number * 10
    elif unit in ("m", "metre", "meter", "metres", "meters"):
        mm = number * 1000
    else:
        mm = number * 1000 if number < 10 else (number * 10 if number < 400 else number)
    return str(round(mm))


def _number(word: str) -> int | None:
    return int(word) if word.isdigit() else NUMBER_WORDS.get(word)


def _alias_hit(alias: str, text: str) -> bool:
    """Prefix match catches German compounds and inflections ("stahlgestell", "oiled").

    Aliases of three letters or fewer must match a whole word: "no" must not hit "noch".
    """
    tail = r"(?![a-zäöüß])" if len(alias) <= 3 else ""
    return re.search(rf"(?<![a-zäöüß]){re.escape(alias)}{tail}", text) is not None


def _choose(choices: tuple[str, ...], text: str) -> str | None:
    """Longest matching alias wins; a tie between different choices stays unresolved."""
    best: list[tuple[int, str]] = []
    for choice in choices:
        for alias in (*ALIASES.get(choice, ()), choice.replace("_", " ")):
            if _alias_hit(alias, text):
                best.append((len(alias), choice))
    if not best:
        return None
    top = max(n for n, _ in best)
    winners = {c for n, c in best if n == top}
    return winners.pop() if len(winners) == 1 else None


def _dimensions(template_id: str, text: str) -> tuple[dict[str, str], str]:
    params: dict[str, str] = {}
    order = DIM_ORDER.get(template_id, ())
    triple = _TRIPLE.search(text)
    rest = text
    if triple and order:
        groups = triple.groups()
        values = [groups[0], groups[2], groups[4]]
        units = [u for u in (groups[1], groups[3], groups[5]) if u]
        unit = units[-1] if units else None
        for name, value in zip(order, values, strict=False):
            if value is not None:
                params[name] = _to_mm(value, unit)
        rest = text[: triple.start()] + " " + text[triple.end() :]
    for m in _NAMED.finditer(rest):
        name = NAMED_DIM[m.group(3)]
        if template_id == "wall_panel" and name == "length":
            name = "width"
        params.setdefault(name, _to_mm(m.group(1), m.group(2)))
    return params, rest


def _quantity(text: str, template: Template) -> int:
    tokens = text.split()
    for i, token in enumerate(tokens):
        word = token.strip(",")
        if any(word.startswith(s.split()[0]) for s in template.synonyms) and i > 0:
            for prev in tokens[max(0, i - 2) : i]:
                n = _number(prev.strip(","))
                if n is not None and n > 1:
                    return n
            return 1
    return 1


def extract_item(clause: str, templates: Mapping[str, Template]) -> ExtractedItem:
    text = normalise(clause)
    template_id = match_template(text, dict(templates))
    custom = any(w in text for w in _CUSTOM)
    if template_id is None:
        return ExtractedItem(
            description=clause.strip(),
            template_id=None,
            confidence=0.0,
            custom=custom,
            evidence=clause.strip(),
        )
    template = templates[template_id]
    params, rest = _dimensions(template_id, text)
    area = _AREA.search(text)
    if area and "area_m2" in template.required:
        params["area_m2"] = area.group(1)
    thick = _THICK.search(rest)
    if thick and "top_thickness" in template.required:
        params["top_thickness"] = thick.group(1)
    for m in _COUNT_OF.finditer(text):
        n = _number(m.group(1))
        key = {"böden": "shelves", "türen": "doors"}.get(m.group(2), m.group(2))
        if n is not None and key in {**template.required, **template.optional}:
            params[key] = str(n)
    for name, spec in {**template.required, **template.optional}.items():
        if spec.choices and name not in params and name != "top_thickness":
            choice = _choose(spec.choices, text)
            if choice is not None:
                params[name] = choice
    return ExtractedItem(
        description=clause.strip(),
        template_id=template_id,
        params=params,
        quantity=_quantity(text, template),
        confidence=0.9,
        custom=custom,
        evidence=clause.strip(),
    )


def extract_enquiry(text: str, templates: Mapping[str, Template]) -> EnquiryExtraction:
    items = [
        extract_item(clause, templates)
        for clause in split_clauses(text)
        if match_template(normalise(clause), dict(templates)) or _looks_like_item(clause)
    ]
    postcode = re.search(r"\b(9\d{4}|[0-8]\d{4})\b", text)
    return EnquiryExtraction(items=items, postcode=postcode.group(1) if postcode else None)


def _looks_like_item(clause: str) -> bool:
    words = ("need", "want", "would like", "build", "brauchen", "möchten", "wall", "level")
    return any(w in clause.lower() for w in words)


def _material_for(template: Template, text: str) -> str | None:
    params = [n for n in template.required if "material" in n or n == "surface"]
    for name in params:
        spec = template.required[name]
        if spec.choices:
            choice = _choose(spec.choices, text)
            if choice is not None:
                return choice
    for word, candidates in MATERIAL_FALLBACK.items():
        if _alias_hit(word, text):
            for cand in candidates:
                if any(cand in (template.required[n].choices or ()) for n in params):
                    return cand
    return None


def extract_changes(text: str, templates: Mapping[str, Template]) -> ChangeExtraction:
    changes: list[ChangeIntent] = []
    for clause in split_clauses(text, on_commas=True):
        t = normalise(clause)
        template_id = match_template(t, dict(templates))
        if any(w in t for w in ("drop", "remove", "delete", "leave out", "weglassen", "entfern")):
            changes.append(ChangeIntent(action=ChangeAction.REMOVE, target_hint=t, evidence=clause))
        elif any(w in t for w in ("move", "shift", "verschieb", "versetz")):
            changes.append(ChangeIntent(action=ChangeAction.MOVE, target_hint=t, evidence=clause))
        elif template_id and any(w in t for w in ("instead of", "statt", " in ")):
            head = t.split("instead of")[0].split("statt")[0]
            material = _material_for(templates[template_id], head)
            changes.append(
                ChangeIntent(
                    action=ChangeAction.REPLACE_MATERIAL,
                    target_hint=t,
                    new_material=material,
                    evidence=clause,
                )
            )
        elif any(
            w in t.split()
            for w in (
                "more",
                "another",
                "add",
                "extra",
                "additional",
                "noch",
                "zusätzlich",
                "weitere",
            )
        ):
            item = extract_item(clause, templates)
            count = next((_number(w) for w in t.split()[:3] if _number(w)), 1) or 1
            item = item.model_copy(update={"quantity": count})
            changes.append(
                ChangeIntent(
                    action=ChangeAction.ADD,
                    target_hint=t if template_id else None,
                    item=item,
                    evidence=clause,
                )
            )
        else:
            changes.append(ChangeIntent(action=ChangeAction.OTHER, evidence=clause))
    return ChangeExtraction(changes=changes)


def _kind(text: str) -> str:
    t = text.lower()
    return (
        "wish"
        if any(w in t for w in ("would like", "maybe", "if possible", "möchten", "gern"))
        else "commitment"
    )


def transcript_requirements(rendered: str, templates: Mapping[str, Template]) -> dict[str, Any]:
    """Rules path for meeting transcripts: one requirement per customer statement naming an item.

    The quote is the customer's full statement, so it is verbatim by construction. Statements
    on the same item are merged in time order: later statements override the fields they name.
    """
    requirements: list[dict[str, Any]] = []
    budget: list[str] = []
    deadlines: list[str] = []
    for line in rendered.splitlines():
        m = re.match(r"^\[([^\]]+)\] ([^:]+): (.*)$", line)
        if not m or not m.group(2).startswith("Customer"):
            continue
        ts, speaker, said = m.groups()
        low = said.lower()
        if any(w in low for w in ("budget", "thousand", "tausend", "eur", "€")):
            budget.append(said)
        if any(
            w in low
            for w in (
                "opening",
                "eröffnung",
                "deadline",
                "january",
                "february",
                "march",
                "april",
                "may",
                "june",
                "close for",
                "week",
            )
        ):
            deadlines.append(said)
        for sentence in split_clauses(said):
            template_id = match_template(normalise(sentence), dict(templates))
            if template_id is None:
                continue
            item = extract_item(sentence, templates)
            requirements.append(
                {
                    "key": template_id,
                    "text": sentence,
                    "item": item.model_dump(),
                    "kind": _kind(sentence),
                    "speaker": speaker,
                    "timestamp": ts,
                    "quote": sentence,
                }
            )
    return {
        "requirements": requirements,
        "budget_mentions": budget,
        "deadline_mentions": deadlines,
        "open_questions": [],
    }


def merge_items(items: Sequence[ExtractedItem]) -> ExtractedItem:
    """Later statements override the parameters and quantity they mention."""
    params: dict[str, str] = {}
    quantity = 1
    custom = False
    for it in items:
        params.update(it.params)
        if it.quantity != 1:
            quantity = it.quantity
        custom = custom or it.custom
    last = items[-1]
    return last.model_copy(
        update={
            "params": params,
            "quantity": quantity,
            "custom": custom,
            "evidence": " / ".join(i.evidence for i in items),
        }
    )
