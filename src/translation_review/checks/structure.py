from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from difflib import SequenceMatcher

from translation_review.checks.places import BLOCK_NOUNS, HEADINGS, Place, find_places
from translation_review.checks.tags import EndTag, Malformed, StartTag, markup_tokens
from translation_review.checks.warnings import Span, Warning, WarningKind

_BLOCKS = {tag: f"A {noun}" for tag, noun in BLOCK_NOUNS.items()} | {
    tag: f"A level {tag[1]} heading" for tag in HEADINGS
}
_INLINE = {
    "br": "A line break",
    "b": "Bold text",
    "strong": "Bold text",
    "em": "Italic text",
    "i": "Italic text",
    "span": "Styled text",
}
_OPTIONAL_END_TAGS = frozenset({"p", "li"})
# Aligning takes cubic time on repetitive markup. Longer changes are still all reported, but the
# places named are only the first ones possible.
_LONGEST_ALIGNMENT = 100


class _Markup:
    """A text's tags, each with its place in plain words."""

    def __init__(self, raw: str) -> None:
        self.raw = raw
        self.tokens = markup_tokens(raw)
        self.places = find_places(self.tokens)

    def start_tags(self) -> list[tuple[StartTag, Place]]:
        return [
            (token, place)
            for token, place in zip(self.tokens, self.places, strict=True)
            if isinstance(token, StartTag)
        ]

    def span(self, token: StartTag | EndTag | Malformed) -> Span:
        return Span(token.start, token.end, self.raw[token.start : token.end])


def compare_structure(original: str, translation: str) -> list[Warning]:
    before, after = _Markup(original), _Markup(translation)
    return [
        *_added_scripts(before, after),
        *_added_event_code(before, after),
        *_changed_links(before, after),
        *_broken_tags(before, after),
        *_changed_formatting(before, after),
    ]


def _added_scripts(before: _Markup, after: _Markup) -> Iterator[Warning]:
    known = sum(tag.name == "script" for tag, _ in before.start_tags())
    scripts = [(tag, place) for tag, place in after.start_tags() if tag.name == "script"]
    for tag, place in scripts[known:]:
        yield _unsafe(f"A script was added {place.tag}", after.span(tag))


def _added_event_code(before: _Markup, after: _Markup) -> Iterator[Warning]:
    known = Counter(
        attribute for tag, _ in before.start_tags() for attribute in _event_attributes(tag)
    )
    for tag, place in after.start_tags():
        for attribute in _event_attributes(tag):
            if known[attribute]:
                known[attribute] -= 1
            else:
                reason = f'Code that runs on "{attribute[0]}" was added {place.content}'
                yield _unsafe(reason, after.span(tag))


def _event_attributes(tag: StartTag) -> list[tuple[str, str]]:
    return [(name, code) for name, code in tag.attributes.items() if name.startswith("on")]


def _changed_links(before: _Markup, after: _Markup) -> Iterator[Warning]:
    old, new = _links(before), _links(after)
    lost = _unmatched(old, new)
    for tag, place in _unmatched(new, old):
        target = _target(tag)
        if lost:
            old_tag, _ = lost.pop(0)
            reason = f'The link to "{_target(old_tag)}" now goes to "{target}", {place.tag}'
            yield _unsafe(reason, after.span(tag), (before.span(old_tag),))
        else:
            yield _unsafe(f'A link to "{target}" was added {place.tag}', after.span(tag))


def _links(markup: _Markup) -> list[tuple[StartTag, Place]]:
    return [(tag, place) for tag, place in markup.start_tags() if tag.name == "a"]


def _target(link: StartTag) -> str:
    return link.attributes.get("href", "")


def _unmatched(
    links: Iterable[tuple[StartTag, Place]], others: Iterable[tuple[StartTag, Place]]
) -> list[tuple[StartTag, Place]]:
    available = Counter(_target(tag) for tag, _ in others)
    left = []
    for tag, place in links:
        if available[_target(tag)]:
            available[_target(tag)] -= 1
        else:
            left.append((tag, place))
    return left


def _unsafe(reason: str, span: Span, original_spans: tuple[Span, ...] = ()) -> Warning:
    return Warning(WarningKind.UNSAFE_MARKUP, reason, original_spans, (span,))


def _broken_tags(before: _Markup, after: _Markup) -> Iterator[Warning]:
    known = Counter(problem for problem, _, _ in _problems(before))
    for problem, token, place in _problems(after):
        if known[problem]:
            known[problem] -= 1
        else:
            reason = f"{problem} {place.tag}"
            yield Warning(
                WarningKind.MALFORMED_MARKUP, reason, translation_spans=(after.span(token),)
            )


def _problems(markup: _Markup) -> list[tuple[str, StartTag | EndTag | Malformed, Place]]:
    broken = [
        ("A tag is broken", token, place)
        for token, place in zip(markup.tokens, markup.places, strict=True)
        if isinstance(token, Malformed)
    ]
    # A broken tag also leaves its partner alone, which is the same mistake.
    return list(broken) or _unbalanced_tags(markup)


def _unbalanced_tags(markup: _Markup) -> list[tuple[str, StartTag | EndTag | Malformed, Place]]:
    problems: list[tuple[str, StartTag | EndTag | Malformed, Place]] = []
    open_tags: list[tuple[StartTag, Place]] = []
    passed_over: list[tuple[StartTag, Place]] = []
    for token, place in zip(markup.tokens, markup.places, strict=True):
        if isinstance(token, StartTag) and token.expects_end_tag:
            open_tags.append((token, place))
        elif isinstance(token, EndTag):
            if any(tag.name == token.name for tag, _ in open_tags):
                while open_tags[-1][0].name != token.name:
                    passed_over.append(open_tags.pop())
                open_tags.pop()
                continue
            late = next((entry for entry in passed_over if entry[0].name == token.name), None)
            if late is None:
                problem = f"A closing </{token.name}> without a start was found"
                problems.append((problem, token, place))
            else:
                passed_over.remove(late)
                if token.name not in _OPTIONAL_END_TAGS:
                    problem = f"The tag <{token.name}> is closed in the wrong order"
                    problems.append((problem, *late))
    problems += [
        (f"The tag <{tag.name}> is never closed", tag, place)
        for tag, place in passed_over + open_tags
        if tag.name not in _OPTIONAL_END_TAGS
    ]
    return problems


def _changed_formatting(before: _Markup, after: _Markup) -> Iterator[Warning]:
    old, new = _formatting(before), _formatting(after)
    old_names, new_names = ([tag.name for tag, _ in tags] for tags in (old, new))
    missing = Counter(old_names) - Counter(new_names)
    added = Counter(new_names) - Counter(old_names)
    if not missing and not added:
        return
    removed_at, inserted_at = _differences(old_names, new_names)
    for tag, place in (old[index] for index in removed_at):
        if missing[tag.name]:
            missing[tag.name] -= 1
            reason = f"{_title(tag)} is missing {place.tag}"
            yield Warning(_formatting_kind(tag), reason, original_spans=(before.span(tag),))
    for tag, place in (new[index] for index in inserted_at):
        if added[tag.name]:
            added[tag.name] -= 1
            reason = f"{_title(tag)} was added {place.tag}"
            yield Warning(_formatting_kind(tag), reason, translation_spans=(after.span(tag),))


def _formatting(markup: _Markup) -> list[tuple[StartTag, Place]]:
    return [
        (tag, place)
        for tag, place in markup.start_tags()
        if tag.name in _BLOCKS or tag.name in _INLINE
    ]


def _title(tag: StartTag) -> str:
    return _BLOCKS.get(tag.name) or _INLINE[tag.name]


def _formatting_kind(tag: StartTag) -> WarningKind:
    if tag.name in _BLOCKS:
        return WarningKind.BLOCK_STRUCTURE
    return WarningKind.INLINE_STRUCTURE


def _differences(old: Sequence[str], new: Sequence[str]) -> tuple[list[int], list[int]]:
    """The positions of removed and of inserted tags."""
    start = 0
    while start < min(len(old), len(new)) and old[start] == new[start]:
        start += 1
    old_end, new_end = len(old), len(new)
    while min(old_end, new_end) > start and old[old_end - 1] == new[new_end - 1]:
        old_end, new_end = old_end - 1, new_end - 1
    if max(old_end, new_end) - start > _LONGEST_ALIGNMENT:
        return list(range(start, old_end)), list(range(start, new_end))
    removed: list[int] = []
    inserted: list[int] = []
    matcher = SequenceMatcher(None, old[start:old_end], new[start:new_end], autojunk=False)
    for operation, old_from, old_to, new_from, new_to in matcher.get_opcodes():
        if operation != "equal":
            removed += range(start + old_from, start + old_to)
            inserted += range(start + new_from, start + new_to)
    return removed, inserted
