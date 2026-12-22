import re

from translation_review.checks.tags import visible_text
from translation_review.checks.warnings import Span, Warning, WarningKind

# An apostrophe next to a letter makes it part of a word, as in the Italian "L'interno".
_SIZE = re.compile(
    r"""(?<![\w'\N{RIGHT SINGLE QUOTATION MARK}])(?:
        (?:US|UK|EU|IT)[ ]?\d{1,2}(?:[.,]5)?(?![.,]?\d)
        |(?<!\d[^\S\n])(?:XXS|XS|S|M|L|XL|XXL|3XL)
    )(?![\w'\N{RIGHT SINGLE QUOTATION MARK}])""",
    re.VERBOSE,
)


def find_sizes(text: str) -> list[Span]:
    visible = visible_text(text)
    return [visible.span(*match.span()) for match in _SIZE.finditer(visible.text)]


def compare_sizes(original: str, translation: str) -> list[Warning]:
    before = {_canonical(span): span for span in find_sizes(original)}
    after = {_canonical(span): span for span in find_sizes(translation)}
    missing = tuple(span for size, span in before.items() if size not in after)
    added = tuple(span for size, span in after.items() if size not in before)
    if not missing and not added:
        return []
    return [Warning(WarningKind.SIZE_CHANGED, _reason(missing, added), missing, added)]


def _canonical(size: Span) -> str:
    return size.text.replace(" ", "").replace(",", ".")


def _reason(missing: tuple[Span, ...], added: tuple[Span, ...]) -> str:
    if len(missing) == len(added) == 1:
        return f'Size "{missing[0].text}" in the original became "{added[0].text}"'
    changes = [f'Size "{span.text}" is missing from the translation' for span in missing]
    changes += [f'Size "{span.text}" was added in the translation' for span in added]
    return ". ".join(changes)
