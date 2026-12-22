import pytest

from translation_review.checks.placeholders import compare_placeholders
from translation_review.checks.warnings import WarningKind


@pytest.mark.parametrize(
    ("original", "translation", "reason"),
    [
        (
            "Size {{ size }}",
            "Taglia {{ taglia }}",
            'The placeholder "{{ size }}" became "{{ taglia }}"',
        ),
        (
            "{count} left",
            "Rimasti",
            'The placeholder "{count}" is missing from the translation',
        ),
        ("Left", "Rimasti {count}", 'The placeholder "{count}" was added in the translation'),
        (
            "{count} of {count}",
            "{count}",
            'The placeholder "{count}" is missing from the translation',
        ),
    ],
)
def test_changed_missing_or_added_placeholder_is_reported(
    original: str, translation: str, reason: str
) -> None:
    [warning] = compare_placeholders(original, translation)

    assert warning.kind is WarningKind.PLACEHOLDER_CHANGED
    assert warning.reason == reason


def test_placeholder_in_another_position_gives_no_warning() -> None:
    assert compare_placeholders("{{ size }}, {count} left", "{count} in {{ size }}") == []


def test_braces_in_a_style_element_are_not_placeholders() -> None:
    assert compare_placeholders("<style>p { margin: 0 }</style>Coat", "Cappotto") == []
