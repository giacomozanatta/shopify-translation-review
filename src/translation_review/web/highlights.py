from collections.abc import Iterator, Sequence
from enum import Enum

from translation_review.checks.tags import EndTag, StartTag, tokenize
from translation_review.checks.warnings import Span


class Style(Enum):
    TEXT = "text"
    TAG = "tag"
    MARK = "mark"


def segments(text: str, spans: Sequence[Span]) -> Iterator[tuple[str, Style]]:
    """Split the text into pieces: words, tags, and whatever a warning points at."""
    # A broken tag may have swallowed words, so it is not treated as a tag.
    tags = [(t.start, t.end) for t in tokenize(text) if isinstance(t, StartTag | EndTag)]
    position = 0
    for start, end in _merged(spans):
        yield from _unmarked(text, position, start, tags)
        yield text[start:end], Style.MARK
        position = end
    yield from _unmarked(text, position, len(text), tags)


def _unmarked(
    text: str, start: int, end: int, tags: Sequence[tuple[int, int]]
) -> Iterator[tuple[str, Style]]:
    position = start
    for tag_start, tag_end in tags:
        # A mark may cover part of a tag.
        first, last = max(tag_start, start), min(tag_end, end)
        if first < last:
            if first > position:
                yield text[position:first], Style.TEXT
            yield text[first:last], Style.TAG
            position = last
    if position < end:
        yield text[position:end], Style.TEXT


def _merged(spans: Sequence[Span]) -> list[tuple[int, int]]:
    merged: list[tuple[int, int]] = []
    for start, end in sorted((span.start, span.end) for span in spans):
        if merged and start < merged[-1][1]:
            merged[-1] = merged[-1][0], max(end, merged[-1][1])
        elif start < end:
            merged.append((start, end))
    return merged
