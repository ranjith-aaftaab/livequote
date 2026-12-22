"""Replace personal data with placeholders before any LLM call and restore it afterwards."""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")),
    ("IBAN", re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,3})?\b")),
    ("PHONE", re.compile(r"(?<![\w])(?:\+49|0049|0)[\d /-]{7,}\d")),
    (
        "ADDRESS",
        re.compile(
            r"\b[A-ZÄÖÜ][\wäöüß-]*(?:straße|strasse|str\.|weg|platz|gasse|allee|ring)\s+\d+\w?",
            re.IGNORECASE,
        ),
    ),
)


@dataclass
class Redactor:
    """One redactor per conversation so placeholders stay stable across calls."""

    names: list[str] = field(default_factory=list)
    mapping: dict[str, str] = field(default_factory=dict)
    count: int = 0

    def add_names(self, names: Iterable[str]) -> None:
        for name in names:
            cleaned = name.strip()
            if cleaned and cleaned not in self.names:
                self.names.append(cleaned)
                for part in cleaned.split():
                    if len(part) > 2 and part not in self.names:
                        self.names.append(part)

    def _placeholder(self, kind: str, value: str) -> str:
        for key, original in self.mapping.items():
            if original == value:
                return key
        index = sum(1 for k in self.mapping if k.startswith(f"[{kind}_")) + 1
        key = f"[{kind}_{index}]"
        self.mapping[key] = value
        return key

    def redact(self, text: str) -> str:
        for kind, pattern in _PATTERNS:
            text = self._sub(kind, pattern, text)
        for name in sorted(self.names, key=len, reverse=True):
            text = self._sub("PERSON", re.compile(rf"(?<!\w){re.escape(name)}(?!\w)"), text)
        return text

    def _sub(self, kind: str, pattern: re.Pattern[str], text: str) -> str:
        def replace(match: re.Match[str]) -> str:
            return self._placeholder(kind, match.group(0))

        result, n = pattern.subn(replace, text)
        self.count += n
        return result

    def restore(self, text: str) -> str:
        for key in sorted(self.mapping, key=len, reverse=True):
            text = text.replace(key, self.mapping[key])
        return text
