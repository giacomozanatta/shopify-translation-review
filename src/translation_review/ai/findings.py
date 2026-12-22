import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from translation_review.ai.model import ModelError
from translation_review.checks.quantities import amounts_match
from translation_review.checks.tags import VisibleText, visible_text
from translation_review.checks.units import UNITS, normalise
from translation_review.checks.warnings import Span, Warning, WarningKind

_VERDICTS = {
    "preserved": None,
    "not_preserved": WarningKind.AI_MEANING,
    "unsure": WarningKind.AI_UNSURE,
}


@dataclass(frozen=True)
class _Fact:
    part: str
    subject: str
    value: str
    unit: str
    quote: str

    @property
    def topic(self) -> tuple[str, str]:
        return self.part.casefold(), self.subject.casefold()

    @property
    def shown_value(self) -> str:
        return f"{self.value} {self.unit}".strip()


def findings(answer: Mapping[str, Any], original: str, translation: str) -> list[Warning]:
    """What the answer proves with quotes from the texts. The rest of it is ignored."""
    try:
        original_facts = [_Fact(**fact) for fact in answer["original_facts"]]
        translation_facts = [_Fact(**fact) for fact in answer["translation_facts"]]
        kind = _VERDICTS[answer["meaning"]]
        # The model sometimes escapes quotation marks twice.
        reason = str(answer["reason"]).replace('\\"', '"')
        quotes = [*answer["original_quotes"]], [*answer["translation_quotes"]]
    except (KeyError, TypeError) as error:
        raise ModelError("no answer in the expected format") from error
    texts = visible_text(original), visible_text(translation)
    warnings = _different_facts(original_facts, translation_facts, texts)
    if kind is not None:
        warnings += _warning(kind, reason, quotes, texts)
    return warnings


def _different_facts(
    original: Sequence[_Fact], translation: Sequence[_Fact], texts: tuple[VisibleText, VisibleText]
) -> list[Warning]:
    """Facts that only one side has are left out: the model may have named them differently."""
    warnings = []
    for topic in dict.fromkeys(fact.topic for fact in original):
        before = [fact for fact in original if fact.topic == topic]
        after = [fact for fact in translation if fact.topic == topic]
        if after and not any(_same_value(first, second) for first in before for second in after):
            first, second = before[0], after[0]
            reason = (
                f'{first.part}, {first.subject}: "{first.shown_value}" in the original, '
                f'"{second.shown_value}" in the translation'
            )
            quotes = [first.quote], [second.quote]
            warnings += _warning(WarningKind.AI_FACT, reason, quotes, texts)
    return warnings


def _same_value(first: _Fact, second: _Fact) -> bool:
    try:
        amounts = Decimal(first.value), Decimal(second.value)
    except InvalidOperation:
        amounts = None
    if amounts is None or not all(amount.is_finite() for amount in amounts):
        return first.shown_value.casefold() == second.shown_value.casefold()
    # Other units are words such as "pockets", which may be left out or written in another form.
    units = [unit if unit.lower() in UNITS else None for unit in (first.unit, second.unit)]
    (dimension, amount), (other_dimension, other) = map(normalise, amounts, units)
    return dimension is other_dimension and amounts_match(amount, other, dimension)


def _warning(
    kind: WarningKind,
    reason: str,
    quotes: tuple[list[str], list[str]],
    texts: tuple[VisibleText, VisibleText],
) -> list[Warning]:
    """One warning, or none when there is no quote or one is not in its text."""
    original, translation = (
        [_find(quote, text) for quote in side] for side, text in zip(quotes, texts, strict=True)
    )
    found = tuple(s for s in original if s), tuple(s for s in translation if s)
    if not any(found) or None in original or None in translation:
        return []
    return [Warning(kind, f"AI check: {reason}", *found)]


def _find(quote: str, text: VisibleText) -> Span | None:
    words = quote.split()
    match = re.search(r"\s+".join(map(re.escape, words)), text.text) if words else None
    return text.span(*match.span()) if match else None
