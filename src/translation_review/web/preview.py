"""Store HTML shown with the page's own elements. Nothing from its tags reaches the page."""

from collections.abc import Iterator, Sequence
from enum import Enum
from html import unescape

from translation_review.checks.places import HEADINGS
from translation_review.checks.tags import (
    EndTag,
    Malformed,
    StartTag,
    Text,
    is_inline,
    markup_tokens,
    tokenize,
)
from translation_review.checks.warnings import Span
from translation_review.web.highlights import Style, segments


class Kind(Enum):
    TEXT = "text"
    MARK = "mark"
    OPEN = "open"
    HEADING = "heading"
    CLOSE = "close"
    BREAK = "break"


type Piece = tuple[Kind, str]

_PARAGRAPH = "p"
_LISTS = frozenset({"ul", "ol"})
_CELLS = frozenset({"th", "td"})
_INLINE = frozenset({"b", "strong", "em", "i"})
_BLOCKS = frozenset({_PARAGRAPH, "li", "table", "tr"}) | _LISTS | _CELLS
# An end tag inside one of these does not close anything outside it.
_CONTAINERS = _BLOCKS - {_PARAGRAPH}


def preview(raw: str, spans: Sequence[Span]) -> Iterator[Piece]:
    """The formatted text as pieces in order, in which every element opened is also closed."""
    builder = _Builder()
    for token in markup_tokens(raw):
        match token:
            case Text():
                for text, style in _cut(raw, token, spans):
                    yield from builder.text(unescape(text), style)
            case Malformed():
                for text, style in _cut(raw, token, spans):
                    yield from builder.text(text, style)
            case StartTag(name="br"):
                yield from builder.line_break()
            case StartTag(name=name):
                yield from builder.start(name)
            case EndTag(name=name):
                yield from builder.end(name)
    yield from builder.finish()


def points_inside_tags(raw: str, spans: Sequence[Span]) -> bool:
    """Whether some span marks nothing that a reader of the formatted text can see."""
    texts = [t for t in tokenize(raw) if isinstance(t, Text | Malformed)]
    return any(
        not any(text.start < span.end and span.start < text.end for text in texts) for span in spans
    )


def _cut(raw: str, token: Text | Malformed, spans: Sequence[Span]) -> Iterator[tuple[str, Style]]:
    inside = [
        Span(max(span.start, token.start) - token.start, min(span.end, token.end) - token.start, "")
        for span in spans
        if span.start < token.end and token.start < span.end
    ]
    return segments(raw[token.start : token.end], inside)


class _Builder:
    def __init__(self) -> None:
        self._open: list[str] = []
        # Whether text came last, and whether a block that is left out has ended since.
        self._after_text = False
        self._separate = False

    def text(self, text: str, style: Style) -> Iterator[Piece]:
        if not text.strip() and self._parent() in _LISTS | {"table", "tr"}:
            return
        yield from self._make_room_for_content()
        if text.strip():
            if self._separate and self._after_text:
                yield Kind.BREAK, ""
            self._separate = False
            self._after_text = True
        yield (Kind.MARK if style is Style.MARK else Kind.TEXT), text

    def line_break(self) -> Iterator[Piece]:
        yield from self._make_room_for_content()
        self._separate = self._after_text = False
        yield Kind.BREAK, ""

    def start(self, name: str) -> Iterator[Piece]:
        kind = Kind.OPEN
        if name in HEADINGS:
            # A real heading would become part of the page's own outline.
            kind, name = Kind.HEADING, _PARAGRAPH
        elif name == "li" and not self._is_open(_LISTS):
            name = _PARAGRAPH
        if name in _INLINE:
            yield from self._make_room_for_content()
        elif name in _BLOCKS:
            yield from self._close_before(name)
            if name in _CELLS | {"tr"} and not self._is_open({"table"}):
                self._separate = True
                return
            if name in _CELLS and self._parent() == "table":
                yield self._opened("tr")
            elif name not in _CELLS | {"tr", "li"}:
                yield from self._make_room_for_content()
        else:
            self._separate |= not is_inline(name)
            return
        yield self._opened(name, kind)

    def end(self, name: str) -> Iterator[Piece]:
        if name in HEADINGS:
            name = _PARAGRAPH
        if name == "li" and not self._is_open({"li"}):
            name = _PARAGRAPH
        if name in _INLINE:
            yield from self._close({name}, within=_BLOCKS)
        elif name == _PARAGRAPH:
            yield from self._close({name}, within=_CONTAINERS)
        elif name in _BLOCKS:
            yield from self._close({name}, within=frozenset())
        else:
            self._separate |= not is_inline(name)

    def finish(self) -> Iterator[Piece]:
        while self._open:
            yield self._closed()

    def _close_before(self, name: str) -> Iterator[Piece]:
        """Close what cannot contain this block, whose end tag may have been left out."""
        yield from self._close({_PARAGRAPH}, within=_CONTAINERS)
        if name == "li":
            yield from self._close({"li"}, within=_LISTS)
        elif name in _CELLS:
            yield from self._close(_CELLS, within=frozenset({"tr", "table"}))
        elif name == "tr":
            yield from self._close({"tr"}, within=frozenset({"table"}))

    def _make_room_for_content(self) -> Iterator[Piece]:
        """Browsers move text out of a table when it is not in a cell."""
        if self._parent() == "table":
            yield self._opened("tr")
        if self._parent() == "tr":
            yield self._opened("td")

    def _close(self, names: set[str] | frozenset[str], within: frozenset[str]) -> Iterator[Piece]:
        for depth, name in enumerate(reversed(self._open), start=1):
            if name in names:
                for _ in range(depth):
                    yield self._closed()
                return
            if name in within:
                return

    def _opened(self, name: str, kind: Kind = Kind.OPEN) -> Piece:
        self._open.append(name)
        if name in _BLOCKS:
            self._separate = self._after_text = False
        return kind, name

    def _closed(self) -> Piece:
        name = self._open.pop()
        if name in _BLOCKS:
            self._separate = self._after_text = False
        return Kind.CLOSE, name

    def _parent(self) -> str | None:
        return self._open[-1] if self._open else None

    def _is_open(self, names: set[str] | frozenset[str]) -> bool:
        return not names.isdisjoint(self._open)
