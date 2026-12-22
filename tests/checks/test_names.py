import pytest

from translation_review.checks.names import compare_names
from translation_review.checks.warnings import WarningKind

NAMES = ("Nordvik", "Tarnfell")


@pytest.mark.parametrize("translation", ["Giacca Nordvick", "Giacca", "Giacca nordvik"])
def test_changed_or_missing_name_is_reported(translation: str) -> None:
    [warning] = compare_names("Nordvik Jacket", translation, NAMES)

    assert warning.kind is WarningKind.NAME_ALTERED
    assert warning.reason == 'The name "Nordvik" is missing or changed in the translation'
    assert [span.text for span in warning.original_spans] == ["Nordvik"]


def test_unchanged_name_gives_no_warning() -> None:
    assert compare_names("Nordvik Jacket", "Giacca <b>Nordvik</b>", NAMES) == []


def test_name_inside_a_longer_word_does_not_count() -> None:
    assert compare_names("Nordviking McNordvik", "Giacca", NAMES) == []
    assert len(compare_names("Nordvik Jacket", "Giacca Nordviking", NAMES)) == 1


def test_each_altered_name_is_reported() -> None:
    assert len(compare_names("Nordvik Tarnfell", "Giacca", NAMES)) == 2
