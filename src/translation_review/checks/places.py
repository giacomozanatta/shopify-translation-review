from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from translation_review.checks.tags import EndTag, StartTag, Token

HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")
BLOCK_NOUNS = {
    "p": "paragraph",
    "li": "list item",
    "ul": "list",
    "ol": "list",
    "table": "table",
} | dict.fromkeys(HEADINGS, "heading")

_TEXT_BLOCKS = frozenset({"p", "li", *HEADINGS})
_ORDINALS = "first second third fourth fifth sixth seventh eighth ninth tenth".split()  # noqa: SIM905


@dataclass(frozen=True)
class Place:
    """Where a tag stands, and where its content is."""

    tag: str
    content: str


@dataclass
class _Block:
    name: str
    title: str
    last_closed: str | None = None


def find_places(tokens: Sequence[Token]) -> list[Place]:
    """Describe the position of each token by the text blocks around it."""
    page = _Block("", "")
    open_blocks = [page]
    counts: Counter[str] = Counter()
    places = []
    for token in tokens:
        if isinstance(token, StartTag) and token.name in BLOCK_NOUNS:
            # The end tags of paragraphs and list items may be left out.
            if open_blocks[-1].name == "p" or open_blocks[-1].name == token.name == "li":
                _close(open_blocks)
            before = _describe(open_blocks[-1])
            noun = BLOCK_NOUNS[token.name]
            counts[noun] += 1
            open_blocks.append(_Block(token.name, _title(noun, counts[noun])))
            places.append(Place(before, _describe(open_blocks[-1])))
        else:
            if isinstance(token, EndTag) and any(b.name == token.name for b in open_blocks[1:]):
                while _close(open_blocks) != token.name:
                    pass
            here = _describe(open_blocks[-1])
            places.append(Place(here, here))
    return places


def _close(open_blocks: list[_Block]) -> str:
    closed = open_blocks.pop()
    open_blocks[-1].last_closed = closed.title
    return closed.name


def _title(noun: str, number: int) -> str:
    if number <= len(_ORDINALS):
        return f"the {_ORDINALS[number - 1]} {noun}"
    return f"{noun} {number}"


def _describe(block: _Block) -> str:
    if block.name in _TEXT_BLOCKS:
        return f"in {block.title}"
    if block.last_closed:
        return f"after {block.last_closed}"
    return f"at the start of {block.title}" if block.title else "at the start"
