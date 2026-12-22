import re
from collections.abc import Sequence

from translation_review.checks.tags import visible_text
from translation_review.checks.warnings import Warning, WarningKind


def compare_names(original: str, translation: str, protected_names: Sequence[str]) -> list[Warning]:
    before = visible_text(original)
    after = visible_text(translation).text
    warnings = []
    for name in protected_names:
        pattern = re.compile(rf"(?<!\w){re.escape(name)}(?!\w)")
        match = pattern.search(before.text)
        if match and not pattern.search(after):
            reason = f'The name "{name}" is missing or changed in the translation'
            span = before.span(*match.span())
            warnings.append(Warning(WarningKind.NAME_ALTERED, reason, (span,)))
    return warnings
