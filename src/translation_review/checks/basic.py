from collections.abc import Sequence

from translation_review.catalogue import Field, Translation
from translation_review.checks.tags import visible_text
from translation_review.checks.warnings import Warning, WarningKind

_SHORTEST_CHECKED_LENGTH = 20


def check_empty(original: str, translation: str) -> list[Warning]:
    if translation.strip() and (_words(translation) or not _words(original)):
        return []
    return [Warning(WarningKind.EMPTY, "The translation is empty")]


def check_identical(translation: Translation, protected_names: Sequence[str]) -> list[Warning]:
    original = translation.text.value
    if (
        translation.value != original
        or translation.text.field is Field.TITLE
        or _words(original) in protected_names
    ):
        return []
    return [Warning(WarningKind.IDENTICAL, "The translation is identical to the original")]


def check_length(original: str, translation: str) -> list[Warning]:
    before, after = len(_words(original)), len(_words(translation))
    # An empty text has its own warning.
    if after == 0 or before < _SHORTEST_CHECKED_LENGTH or before <= 2 * after <= 4 * before:
        return []
    size = "less than half" if after < before else "more than twice"
    return [Warning(WarningKind.UNUSUAL_LENGTH, f"The translation is {size} the original's length")]


def check_outdated(outdated: bool) -> list[Warning]:
    if not outdated:
        return []
    return [Warning(WarningKind.OUTDATED, "The original changed after this translation was made")]


def _words(text: str) -> str:
    return " ".join(visible_text(text).text.split())
