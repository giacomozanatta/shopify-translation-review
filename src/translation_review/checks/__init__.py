from collections.abc import Sequence

from translation_review.catalogue import Locale, Translation
from translation_review.checks.basic import (
    check_empty,
    check_identical,
    check_length,
    check_outdated,
)
from translation_review.checks.names import compare_names
from translation_review.checks.placeholders import compare_placeholders
from translation_review.checks.quantities import compare_quantities, extract_quantities
from translation_review.checks.sizes import compare_sizes
from translation_review.checks.structure import compare_structure
from translation_review.checks.warnings import Warning


def check_translation(
    translation: Translation, protected_names: Sequence[str]
) -> tuple[Warning, ...]:
    original, value = translation.text.value, translation.value
    empty = check_empty(original, value)
    if not value.strip():
        # Every other warning would only repeat that nothing is there.
        return tuple(empty)
    return (
        *empty,
        *check_outdated(translation.outdated),
        *check_identical(translation, protected_names),
        *compare_quantities(
            extract_quantities(original, Locale.EN), extract_quantities(value, translation.locale)
        ),
        *compare_sizes(original, value),
        *compare_names(original, value, protected_names),
        *compare_placeholders(original, value),
        *compare_structure(original, value),
        *check_length(original, value),
    )
