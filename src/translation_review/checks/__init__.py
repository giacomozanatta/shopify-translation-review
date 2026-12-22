from collections.abc import Sequence

from translation_review.catalogue import Locale, Translation
from translation_review.checks.quantities import compare_quantities, extract_quantities
from translation_review.checks.sizes import compare_sizes
from translation_review.checks.warnings import Warning


def check_translation(
    translation: Translation, protected_names: Sequence[str]
) -> tuple[Warning, ...]:
    original = translation.text.value
    return (
        *compare_quantities(
            extract_quantities(original, Locale.EN),
            extract_quantities(translation.value, translation.locale),
        ),
        *compare_sizes(original, translation.value),
    )
