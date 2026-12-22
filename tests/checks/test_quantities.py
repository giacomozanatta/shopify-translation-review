from decimal import Decimal

import pytest

from translation_review.catalogue import Locale
from translation_review.checks.quantities import compare_quantities, extract_quantities
from translation_review.checks.units import Dimension
from translation_review.checks.warnings import Span, Warning, WarningKind


def compare(original: str, translation: str, locale: Locale = Locale.IT) -> list[Warning]:
    return compare_quantities(
        extract_quantities(original, Locale.EN), extract_quantities(translation, locale)
    )


def kinds(original: str, translation: str, locale: Locale = Locale.IT) -> list[WarningKind]:
    return [warning.kind for warning in compare(original, translation, locale)]


def test_extraction_keeps_words_and_offsets_as_written() -> None:
    text = "<p>Weighs <b>2.2</b> lb.</p>"

    [quantity] = extract_quantities(text, Locale.EN)

    assert quantity.span.text == "2.2 lb"
    assert text[quantity.span.start : quantity.span.end] == "2.2</b> lb"
    assert quantity.dimension is Dimension.WEIGHT


def test_in_after_a_number_is_inches_only_in_english() -> None:
    [english] = extract_quantities("28 in long", Locale.EN)
    [italian] = extract_quantities("2 in tutto", Locale.IT)
    [dutch] = extract_quantities("2 in totaal", Locale.NL)

    assert english.dimension is Dimension.LENGTH
    assert italian.dimension is Dimension.PLAIN
    assert dutch.dimension is Dimension.PLAIN


def test_unit_must_be_a_whole_word() -> None:
    [quantity] = extract_quantities("2 maniche", Locale.IT)

    assert quantity.dimension is Dimension.PLAIN
    assert quantity.span.text == "2"


@pytest.mark.parametrize("text", ["Size EU 42", "Size EU 42.5", "Sizes S to 3XL"])
def test_numbers_inside_size_labels_are_not_quantities(text: str) -> None:
    assert extract_quantities(text, Locale.EN) == []


def test_quantities_in_attributes_are_ignored() -> None:
    assert extract_quantities('<img src="a.png" width="30" alt="5 kg">', Locale.EN) == []


def test_numbers_in_separate_list_items_are_not_joined() -> None:
    quantities = extract_quantities("<ul><li>5</li><li>10 cm</li></ul>", Locale.EN)

    assert [quantity.span.text for quantity in quantities] == ["5", "10 cm"]


def test_character_references_are_read_as_the_characters_they_stand_for() -> None:
    [quantity] = extract_quantities("Men&#39;s, wash at 30&nbsp;&deg;C", Locale.EN)

    assert quantity.dimension is Dimension.TEMPERATURE
    assert quantity.usual == Decimal(30)


def test_minus_sign_counts_for_temperatures_and_not_for_ranges() -> None:
    [frost] = extract_quantities("Down to -10 °C", Locale.EN)
    warm = extract_quantities("Wash at 30-40 °C", Locale.EN)

    assert frost.usual == Decimal(-10)
    assert [quantity.usual for quantity in warm] == [Decimal(30), Decimal(40)]


def test_converted_weight_within_tolerance_gives_no_warning() -> None:
    assert kinds("Weighs 2.2 lb", "Pesa 1 kg") == []


def test_unit_swapped_without_converting_is_a_mismatch_naming_both() -> None:
    [warning] = compare("Weighs 2.2 lb", "Pesa 2,2 kg")

    assert warning.kind is WarningKind.QUANTITY_MISMATCH
    assert warning.reason == '"2.2 lb" in the original became "2,2 kg"'
    assert warning.original_spans == (Span(7, 13, "2.2 lb"),)
    assert warning.translation_spans == (Span(5, 11, "2,2 kg"),)


def test_different_order_gives_no_warning() -> None:
    assert kinds("80% wool, 2 pockets, 1 kg", "1 kg, 2 tasche, 80% lana") == []


def test_added_equivalent_gives_no_warning() -> None:
    assert kinds("Weighs 2.2 lb", "Pesa 1 kg (2,2 lb)") == []
    assert kinds("Weighs 1 kg (2.2 lb)", "Pesa 2,2 lb") == []


def test_converted_temperature_gives_no_warning() -> None:
    assert kinds("Wash at 86 °F", "Lavare a 30 °C") == []


@pytest.mark.parametrize(
    ("original", "translation", "expected"),
    [
        ("100 g", "98 g", []),
        ("100 g", "97,9 g", [WarningKind.QUANTITY_MISMATCH]),
        ("98 g", "100 g", []),
        ("97.9 g", "100 g", [WarningKind.QUANTITY_MISMATCH]),
        ("30 °C", "31 °C", []),
        ("30 °C", "31,1 °C", [WarningKind.QUANTITY_MISMATCH]),
        ("100%", "99%", [WarningKind.QUANTITY_MISMATCH]),
        ("100 buttons", "99 bottoni", [WarningKind.QUANTITY_MISMATCH]),
    ],
)
def test_tolerance_limits(original: str, translation: str, expected: list[WarningKind]) -> None:
    assert kinds(original, translation) == expected


def test_same_digits_with_different_usual_values_are_ambiguous() -> None:
    [warning] = compare("Weighs 1.500 kg", "Pesa 1.500 kg")

    assert warning.kind is WarningKind.AMBIGUOUS_NUMBER
    assert '"1.500 kg"' in warning.reason
    assert warning.original_spans
    assert warning.translation_spans


def test_english_decimal_point_kept_in_italian_is_ambiguous() -> None:
    assert kinds("Weighs 1.5 kg", "Pesa 1.5 kg") == [WarningKind.AMBIGUOUS_NUMBER]


def test_grouping_separators_of_each_language_match() -> None:
    assert kinds("1,500 stitches", "1.500 punti") == []


def test_missing_number_is_a_mismatch() -> None:
    [warning] = compare("With 2 pockets", "Con tasche")

    assert warning.kind is WarningKind.QUANTITY_MISMATCH
    assert warning.reason == '"2" in the original is missing from the translation'


def test_added_number_is_a_mismatch() -> None:
    [warning] = compare("With pockets", "Con 2 tasche")

    assert warning.kind is WarningKind.QUANTITY_MISMATCH
    assert warning.reason == '"2" in the translation is not in the original'


def test_unit_of_another_dimension_is_a_mismatch() -> None:
    assert set(kinds("5 kg", "5 cm")) == {WarningKind.QUANTITY_MISMATCH}
