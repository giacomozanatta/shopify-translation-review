import pytest

from translation_review.checks.sizes import compare_sizes, find_sizes
from translation_review.checks.warnings import WarningKind


def test_size_moved_to_another_system_is_reported() -> None:
    [warning] = compare_sizes("Size EU 42", "Taglia IT 46")

    assert warning.kind is WarningKind.SIZE_CHANGED
    assert '"EU 42"' in warning.reason
    assert '"IT 46"' in warning.reason
    assert [span.text for span in warning.original_spans] == ["EU 42"]
    assert [span.text for span in warning.translation_spans] == ["IT 46"]


def test_unchanged_letter_size_gives_no_warning() -> None:
    assert compare_sizes("Size M", "Taglia M") == []


def test_added_letter_size_is_reported() -> None:
    [warning] = compare_sizes("Sizes S, M", "Taglie S, M, XL")

    assert warning.kind is WarningKind.SIZE_CHANGED
    assert warning.reason == 'Size "XL" was added in the translation'


def test_missing_size_is_reported() -> None:
    [warning] = compare_sizes("Sizes S, M", "Taglie S")

    assert warning.reason == 'Size "M" is missing from the translation'


@pytest.mark.parametrize(
    "text", ["2 m", "2 M", "2M", "MEN", "L'interno", "L\N{RIGHT SINGLE QUOTATION MARK}interno"]
)
def test_other_letters_are_not_sizes(text: str) -> None:
    assert find_sizes(text) == []


@pytest.mark.parametrize("size", ["XXS", "XS", "S", "M", "L", "XL", "XXL", "3XL"])
def test_every_letter_size_is_found_whole(size: str) -> None:
    assert [span.text for span in find_sizes(f"Size {size}.")] == [size]


def test_half_size_written_with_a_comma_is_the_same_size() -> None:
    assert compare_sizes("Size EU 42.5", "Taglia EU 42,5") == []


def test_spacing_inside_a_labelled_size_does_not_matter() -> None:
    assert compare_sizes("Size EU 42", "Taglia EU42") == []


def test_size_in_an_attribute_is_ignored() -> None:
    assert compare_sizes('<p title="M">Coat</p>', "<p>Cappotto</p>") == []
