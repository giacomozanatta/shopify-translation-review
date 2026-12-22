import re
from collections import Counter
from collections.abc import Sequence
from itertools import zip_longest

from translation_review.checks.tags import visible_text
from translation_review.checks.warnings import Span, Warning, WarningKind

_PLACEHOLDER = re.compile(r"\{\{[^{}]*\}\}|\{[^{}]*\}")


def compare_placeholders(original: str, translation: str) -> list[Warning]:
    before = _find_placeholders(original)
    after = _find_placeholders(translation)
    pairs = zip_longest(_without(before, after), _without(after, before))
    return [_warning(missing, added) for missing, added in pairs]


def _find_placeholders(text: str) -> list[Span]:
    visible = visible_text(text)
    return [visible.span(*match.span()) for match in _PLACEHOLDER.finditer(visible.text)]


def _without(placeholders: Sequence[Span], others: Sequence[Span]) -> list[Span]:
    available = Counter(other.text for other in others)
    left = []
    for placeholder in placeholders:
        if available[placeholder.text]:
            available[placeholder.text] -= 1
        else:
            left.append(placeholder)
    return left


def _warning(missing: Span | None, added: Span | None) -> Warning:
    if missing and added:
        reason = f'The placeholder "{missing.text}" became "{added.text}"'
    elif missing:
        reason = f'The placeholder "{missing.text}" is missing from the translation'
    elif added:
        reason = f'The placeholder "{added.text}" was added in the translation'
    return Warning(
        WarningKind.PLACEHOLDER_CHANGED,
        reason,
        (missing,) if missing else (),
        (added,) if added else (),
    )
