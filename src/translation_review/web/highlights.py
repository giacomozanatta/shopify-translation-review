from collections.abc import Iterator, Sequence

from translation_review.checks.warnings import Span


def segments(text: str, spans: Sequence[Span]) -> Iterator[tuple[str, bool]]:
    """Split the text into pieces, each with whether a warning points at it."""
    position = 0
    for start, end in _merged(spans):
        if start > position:
            yield text[position:start], False
        yield text[start:end], True
        position = end
    if position < len(text):
        yield text[position:], False


def _merged(spans: Sequence[Span]) -> list[tuple[int, int]]:
    merged: list[tuple[int, int]] = []
    for start, end in sorted((span.start, span.end) for span in spans):
        if merged and start < merged[-1][1]:
            merged[-1] = merged[-1][0], max(end, merged[-1][1])
        elif start < end:
            merged.append((start, end))
    return merged
