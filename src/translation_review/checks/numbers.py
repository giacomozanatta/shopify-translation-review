import re
from dataclasses import dataclass
from decimal import Decimal

from translation_review.catalogue import Locale

NUMBER_PATTERN = r"(?:\d{1,3}(?:[.,]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?)(?!\d)"

_POINT_DECIMAL = re.compile(r"(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?")
_COMMA_DECIMAL = re.compile(r"(?:\d+|\d{1,3}(?:\.\d{3})+)(?:,\d+)?")


@dataclass(frozen=True)
class Reading:
    """The value in the format of the text's language, and in the opposite format."""

    usual: Decimal | None
    other: Decimal | None


def read_number(written: str, locale: Locale) -> Reading:
    with_point = _read_with_decimal_point(written)
    with_comma = _read_with_decimal_comma(written)
    usual, other = (with_point, with_comma) if locale is Locale.EN else (with_comma, with_point)
    return Reading(usual, None if other == usual else other)


def _read_with_decimal_point(written: str) -> Decimal | None:
    if not _POINT_DECIMAL.fullmatch(written):
        return None
    return Decimal(written.replace(",", ""))


def _read_with_decimal_comma(written: str) -> Decimal | None:
    if not _COMMA_DECIMAL.fullmatch(written):
        return None
    return Decimal(written.replace(".", "").replace(",", "."))
