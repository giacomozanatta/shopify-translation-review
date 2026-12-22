import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from html import unescape

from translation_review.checks.warnings import Span

_VOID_TAGS = frozenset(
    "area base br col embed hr img input link meta source track wbr".split()  # noqa: SIM905
)
_INLINE_TAGS = frozenset(
    "a abbr b em i mark s small span strong sub sup u".split()  # noqa: SIM905
)
_HIDDEN_CONTENT_TAGS = frozenset({"script", "style"})

_ATTRIBUTE = r"""[^\s"'<>/=]+(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s"'=<>`]+))?"""
_NAME = r"[a-zA-Z][a-zA-Z0-9:-]*"
_MARKUP = re.compile(
    rf"""(?P<comment><!--.*?-->)
    |<(?P<start>{_NAME})(?P<attributes>(?:\s+{_ATTRIBUTE})*)\s*/?>
    |</(?P<end>{_NAME})\s*>
    |(?P<malformed><!--.*|<[a-zA-Z/][^<>]*>?)""",
    re.DOTALL | re.VERBOSE,
)
_ATTRIBUTE_PARTS = re.compile(
    r"""([^\s"'<>/=]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+)))?"""
)
_VISIBLE_PIECE = re.compile(r"&(?:#\d+|#[xX][0-9a-fA-F]+|[a-zA-Z][a-zA-Z0-9]*);|.", re.DOTALL)


@dataclass(frozen=True)
class Token:
    start: int
    end: int


@dataclass(frozen=True)
class Text(Token):
    pass


@dataclass(frozen=True)
class Comment(Token):
    pass


@dataclass(frozen=True)
class Malformed(Token):
    pass


@dataclass(frozen=True)
class StartTag(Token):
    name: str
    attributes: Mapping[str, str]

    @property
    def expects_end_tag(self) -> bool:
        return self.name not in _VOID_TAGS


@dataclass(frozen=True)
class EndTag(Token):
    name: str


@dataclass(frozen=True)
class VisibleText:
    """The text a reader sees, with the raw offsets of each of its characters."""

    text: str
    offsets: tuple[tuple[int, int], ...]

    def span(self, start: int, end: int) -> Span:
        return Span(self.offsets[start][0], self.offsets[end - 1][1], self.text[start:end])


def is_inline(name: str) -> bool:
    """Whether a tag stands within a line of text, instead of separating blocks of text."""
    return name in _INLINE_TAGS


def tokenize(raw: str) -> list[Token]:
    """Split markup into tokens that cover all of it, reporting broken tags as they are."""
    tokens: list[Token] = []
    position = 0
    for match in _MARKUP.finditer(raw):
        if match.start() > position:
            tokens.append(Text(position, match.start()))
        tokens.append(_markup_token(match))
        position = match.end()
    if position < len(raw):
        tokens.append(Text(position, len(raw)))
    return tokens


def _markup_token(match: re.Match[str]) -> Token:
    start, end = match.span()
    if match["comment"]:
        return Comment(start, end)
    if match["start"]:
        return StartTag(start, end, match["start"].lower(), _attributes(match["attributes"]))
    if match["end"]:
        return EndTag(start, end, match["end"].lower())
    return Malformed(start, end)


def _attributes(source: str) -> dict[str, str]:
    attributes: dict[str, str] = {}
    for name, *values in _ATTRIBUTE_PARTS.findall(source):
        # Browsers keep the first of two attributes with the same name.
        attributes.setdefault(name.lower(), unescape("".join(values)))
    return attributes


def markup_tokens(raw: str) -> list[Token]:
    """The tokens of the page itself, without what is written inside scripts and styles."""
    tokens: list[Token] = []
    hidden_by: str | None = None
    for token in tokenize(raw):
        if hidden_by is None:
            tokens.append(token)
            if isinstance(token, StartTag) and token.name in _HIDDEN_CONTENT_TAGS:
                hidden_by = token.name
        elif isinstance(token, EndTag) and token.name == hidden_by:
            tokens.append(token)
            hidden_by = None
    return tokens


def visible_text(raw: str) -> VisibleText:
    """Join the text tokens, with a line break wherever a tag separates blocks of text."""
    pieces = list(_visible_pieces(raw))
    return VisibleText(
        "".join(character for character, _ in pieces), tuple(offsets for _, offsets in pieces)
    )


def _visible_pieces(raw: str) -> Iterator[tuple[str, tuple[int, int]]]:
    for token in markup_tokens(raw):
        if isinstance(token, Text):
            for piece in _VISIBLE_PIECE.finditer(raw, token.start, token.end):
                for character in unescape(piece[0]):
                    # A line break in the source is only a space to the reader.
                    yield " " if character == "\n" else character, piece.span()
        elif isinstance(token, StartTag | EndTag) and not is_inline(token.name):
            yield "\n", (token.start, token.end)
