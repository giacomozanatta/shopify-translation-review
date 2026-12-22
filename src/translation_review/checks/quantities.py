import re
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from translation_review.catalogue import Locale
from translation_review.checks.numbers import NUMBER_PATTERN, read_number
from translation_review.checks.sizes import find_sizes
from translation_review.checks.tags import visible_text
from translation_review.checks.units import UNITS, Dimension, normalise
from translation_review.checks.warnings import Span, Warning, WarningKind

_RELATIVE_TOLERANCE = Decimal("0.02")
_TEMPERATURE_TOLERANCE = Decimal(1)

_WORD_UNITS = "|".join(sorted((unit for unit in UNITS if unit != "%"), key=len, reverse=True))
_QUANTITY = re.compile(
    rf"""(?P<minus>(?<!\w)[-\N{{MINUS SIGN}}])?
    (?P<number>{NUMBER_PATTERN})
    (?:[^\S\n]?(?P<unit>%|(?:{_WORD_UNITS})(?![^\W\d_])))?""",
    re.VERBOSE | re.IGNORECASE,
)


@dataclass(frozen=True)
class Quantity:
    """An amount in its base unit, under each valid reading of the number."""

    span: Span
    dimension: Dimension
    usual: Decimal | None
    other: Decimal | None


def extract_quantities(text: str, locale: Locale) -> list[Quantity]:
    visible = visible_text(text)
    sizes = find_sizes(text)
    quantities = []
    for match in _QUANTITY.finditer(visible.text):
        number = visible.span(*match.span("number"))
        if not any(size.start <= number.start < size.end for size in sizes):
            unit = _unit(match, locale)
            is_temperature = unit is not None and unit.startswith("°")
            # Elsewhere a minus sign is a dash or a discount, as in "-20%".
            negative = is_temperature and match["minus"] is not None
            start = match.start() if negative else match.start("number")
            end = match.end("unit") if unit else match.end("number")
            quantities.append(
                _quantity(visible.span(start, end), match["number"], negative, unit, locale)
            )
    return quantities


def _unit(match: re.Match[str], locale: Locale) -> str | None:
    unit: str | None = match["unit"]
    # "in" is an everyday word in Italian and Dutch.
    if unit is not None and unit.lower() == "in" and locale is not Locale.EN:
        return None
    return unit


def _quantity(
    span: Span, number: str, negative: bool, unit: str | None, locale: Locale
) -> Quantity:
    reading = read_number(number, locale)
    sign = -1 if negative else 1
    dimension, _ = normalise(Decimal(0), unit)
    usual, other = (
        None if value is None else normalise(sign * value, unit)[1]
        for value in (reading.usual, reading.other)
    )
    return Quantity(span, dimension, usual, other)


def compare_quantities(
    original: Sequence[Quantity], translation: Sequence[Quantity]
) -> list[Warning]:
    ambiguous: dict[tuple[Quantity, Quantity], None] = {}
    missing = []
    for quantity in original:
        if not any(_match_as_usual(quantity, candidate) for candidate in translation):
            match = _match_with_other_reading(quantity, translation)
            if match is None:
                missing.append(quantity)
            else:
                ambiguous[quantity, match] = None
    added = []
    for quantity in translation:
        if not any(_match_as_usual(quantity, candidate) for candidate in original):
            match = _match_with_other_reading(quantity, original)
            if match is None:
                added.append(quantity)
            else:
                ambiguous[match, quantity] = None
    return _mismatches(missing, added) + [_ambiguity(*pair) for pair in ambiguous]


def _match_as_usual(first: Quantity, second: Quantity) -> bool:
    return first.dimension is second.dimension and _close(
        first.usual, second.usual, first.dimension
    )


def _match_with_other_reading(
    quantity: Quantity, candidates: Sequence[Quantity]
) -> Quantity | None:
    for candidate in candidates:
        if quantity.dimension is candidate.dimension and any(
            _close(first, second, quantity.dimension)
            for first in (quantity.usual, quantity.other)
            for second in (candidate.usual, candidate.other)
        ):
            return candidate
    return None


def _close(first: Decimal | None, second: Decimal | None, dimension: Dimension) -> bool:
    return first is not None and second is not None and amounts_match(first, second, dimension)


def amounts_match(first: Decimal, second: Decimal, dimension: Dimension) -> bool:
    """Whether two amounts in the same base unit are equal, allowing for a rounded conversion."""
    difference = abs(first - second)
    if dimension is Dimension.TEMPERATURE:
        return difference <= _TEMPERATURE_TOLERANCE
    if dimension in (Dimension.WEIGHT, Dimension.LENGTH):
        return difference <= _RELATIVE_TOLERANCE * max(first, second)
    return difference == 0


def _mismatches(missing: Sequence[Quantity], added: Sequence[Quantity]) -> list[Warning]:
    """Pair what disappeared with what appeared, so one mistake gives one warning."""
    warnings = []
    unpaired = list(added)
    for quantity in missing:
        written = quantity.span.text
        became = next((q for q in unpaired if q.dimension is quantity.dimension), None)
        if became is None:
            reason = f'"{written}" in the original is missing from the translation'
            warnings.append(Warning(WarningKind.QUANTITY_MISMATCH, reason, (quantity.span,)))
        else:
            unpaired.remove(became)
            reason = f'"{written}" in the original became "{became.span.text}"'
            warnings.append(
                Warning(WarningKind.QUANTITY_MISMATCH, reason, (quantity.span,), (became.span,))
            )
    for quantity in unpaired:
        reason = f'"{quantity.span.text}" in the translation is not in the original'
        warnings.append(
            Warning(WarningKind.QUANTITY_MISMATCH, reason, translation_spans=(quantity.span,))
        )
    return warnings


def _ambiguity(original: Quantity, translation: Quantity) -> Warning:
    reason = (
        f'"{original.span.text}" in the original and "{translation.span.text}" in the '
        "translation are equal only if the point or comma is read as in the other language"
    )
    return Warning(WarningKind.AMBIGUOUS_NUMBER, reason, (original.span,), (translation.span,))
