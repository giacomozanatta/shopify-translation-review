import re
from collections.abc import Iterator
from difflib import SequenceMatcher
from enum import Enum

from translation_review.catalogue import Field
from translation_review.checks.tags import visible_text

_WORD = re.compile(r"<[^<>]*>|[^\s<]+|<")
_WORDS_AROUND = 3


class Part(Enum):
    SAME = "same"
    REMOVED = "removed"
    ADDED = "added"
    GAP = "gap"


def changes(field: Field, before: str, after: str) -> Iterator[tuple[str, Part]]:
    """The words that differ, with a few around them. Tags are compared only if no word differs."""
    old, new = _WORD.findall(before), _WORD.findall(after)
    if field is Field.DESCRIPTION:
        readable = [visible_text(text).text.split() for text in (before, after)]
        if readable[0] != readable[1]:
            old, new = readable
    if old == new:
        yield before, Part.REMOVED
        yield after, Part.ADDED
        return
    end = 0
    # Without autojunk, which ignores frequent words in long texts.
    matcher = SequenceMatcher(None, old, new, autojunk=False)
    for group in matcher.get_grouped_opcodes(_WORDS_AROUND):
        if group[0][1] > end:
            yield "", Part.GAP
        for operation, first, last, new_first, new_last in group:
            if operation == "equal":
                yield " ".join(old[first:last]), Part.SAME
                continue
            if first < last:
                yield " ".join(old[first:last]), Part.REMOVED
            if new_first < new_last:
                yield " ".join(new[new_first:new_last]), Part.ADDED
        end = group[-1][2]
    if end < len(old):
        yield "", Part.GAP
