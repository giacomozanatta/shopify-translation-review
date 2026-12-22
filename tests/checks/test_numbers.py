from decimal import Decimal

import pytest

from translation_review.catalogue import Locale
from translation_review.checks.numbers import Reading, read_number


def test_english_decimal_point_has_a_single_reading() -> None:
    assert read_number("1.5", Locale.EN) == Reading(usual=Decimal("1.5"), other=None)


@pytest.mark.parametrize("locale", [Locale.IT, Locale.NL])
def test_italian_and_dutch_read_the_comma_as_decimal_mark(locale: Locale) -> None:
    assert read_number("1,5", locale) == Reading(usual=Decimal("1.5"), other=None)


def test_english_grouping_comma_could_also_be_a_decimal_mark() -> None:
    assert read_number("1,500", Locale.EN) == Reading(Decimal(1500), Decimal("1.5"))


def test_italian_grouping_point_could_also_be_a_decimal_mark() -> None:
    assert read_number("1.500", Locale.IT) == Reading(Decimal(1500), Decimal("1.5"))


def test_number_invalid_in_its_own_language_has_only_the_other_reading() -> None:
    assert read_number("1.5", Locale.IT) == Reading(usual=None, other=Decimal("1.5"))


def test_whole_number_reads_the_same_everywhere() -> None:
    assert read_number("30", Locale.NL) == Reading(usual=Decimal(30), other=None)


def test_number_with_both_separators_has_a_single_valid_reading() -> None:
    assert read_number("1,500.25", Locale.EN) == Reading(Decimal("1500.25"), None)
    assert read_number("1,500.25", Locale.IT) == Reading(None, Decimal("1500.25"))


def test_repeated_separator_can_only_group_thousands() -> None:
    assert read_number("1.500.000", Locale.IT) == Reading(Decimal(1500000), None)


def test_values_are_exact_decimals() -> None:
    assert isinstance(read_number("0.1", Locale.EN).usual, Decimal)
