from dataclasses import dataclass
from enum import IntEnum, StrEnum


class Severity(IntEnum):
    LOW = 1
    MEDIUM = 2
    HIGH = 3


class WarningKind(StrEnum):
    EMPTY = "EMPTY"
    IDENTICAL = "IDENTICAL"
    QUANTITY_MISMATCH = "QUANTITY_MISMATCH"
    AMBIGUOUS_NUMBER = "AMBIGUOUS_NUMBER"
    SIZE_CHANGED = "SIZE_CHANGED"
    NAME_ALTERED = "NAME_ALTERED"
    UNSAFE_MARKUP = "UNSAFE_MARKUP"
    MALFORMED_MARKUP = "MALFORMED_MARKUP"
    PLACEHOLDER_CHANGED = "PLACEHOLDER_CHANGED"
    BLOCK_STRUCTURE = "BLOCK_STRUCTURE"
    INLINE_STRUCTURE = "INLINE_STRUCTURE"
    UNUSUAL_LENGTH = "UNUSUAL_LENGTH"
    OUTDATED = "OUTDATED"
    AI_FACT = "AI_FACT"
    AI_MEANING = "AI_MEANING"
    AI_UNSURE = "AI_UNSURE"

    @property
    def severity(self) -> Severity:
        return _SEVERITIES.get(self, Severity.HIGH)


_SEVERITIES = {
    WarningKind.IDENTICAL: Severity.MEDIUM,
    WarningKind.AMBIGUOUS_NUMBER: Severity.MEDIUM,
    WarningKind.BLOCK_STRUCTURE: Severity.MEDIUM,
    WarningKind.INLINE_STRUCTURE: Severity.LOW,
    WarningKind.UNUSUAL_LENGTH: Severity.LOW,
    WarningKind.AI_MEANING: Severity.MEDIUM,
    WarningKind.AI_UNSURE: Severity.LOW,
}


@dataclass(frozen=True)
class Span:
    """Words as a reader sees them, or a tag as written, with their offsets in the raw text."""

    start: int
    end: int
    text: str


@dataclass(frozen=True)
class Warning:
    kind: WarningKind
    reason: str
    original_spans: tuple[Span, ...] = ()
    translation_spans: tuple[Span, ...] = ()
