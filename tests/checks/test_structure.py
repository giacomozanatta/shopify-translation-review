from time import perf_counter

import pytest

from translation_review.checks.structure import compare_structure
from translation_review.checks.warnings import WarningKind


def found(original: str, translation: str) -> list[tuple[WarningKind, str]]:
    return [(w.kind, w.reason) for w in compare_structure(original, translation)]


TWO_PARAGRAPHS = "<p>One</p><p>Two</p>"


@pytest.mark.parametrize(
    ("translation", "reason"),
    [
        (
            "<p>Uno</p><p>Due<script>/* sample */</script></p>",
            "A script was added in the second paragraph",
        ),
        (
            '<p>Uno</p><p onclick="x()">Due</p>',
            'Code that runs on "onclick" was added in the second paragraph',
        ),
        (
            '<p><a href="https://example.com/">Uno</a></p><p>Due</p>',
            'A link to "https://example.com/" was added in the first paragraph',
        ),
    ],
)
def test_added_code_or_link_is_unsafe(translation: str, reason: str) -> None:
    assert found(TWO_PARAGRAPHS, translation) == [(WarningKind.UNSAFE_MARKUP, reason)]


def test_changed_link_target_is_unsafe() -> None:
    assert found('<a href="/a">One</a>', '<a href="/b">Uno</a>') == [
        (WarningKind.UNSAFE_MARKUP, 'The link to "/a" now goes to "/b", at the start')
    ]


def test_changed_event_code_is_unsafe() -> None:
    assert [kind for kind, _ in found('<p onclick="a()">x</p>', '<p onclick="b()">x</p>')] == [
        WarningKind.UNSAFE_MARKUP
    ]


def test_second_link_to_the_same_target_is_an_added_link() -> None:
    link = '<a href="/a">x</a>'

    assert [kind for kind, _ in found(link, link * 2)] == [WarningKind.UNSAFE_MARKUP]


def test_reordered_links_give_no_warning() -> None:
    first, second = '<a href="/a">x</a>', '<a href="/b">y</a>'

    assert found(first + second, second + first) == []


@pytest.mark.parametrize(
    ("translation", "reason"),
    [
        ('<p>Uno</p><p class="x>Due</p>', "A tag is broken after the first paragraph"),
        (
            "<p>Uno</p><p>Due</p></div>",
            "A closing </div> without a start was found after the second paragraph",
        ),
        (
            "<p>Uno</p><p><u><a>Due</u></a></p>",
            "The tag <a> is closed in the wrong order in the second paragraph",
        ),
        (
            "<p>Uno</p><p><strong>Due</p>",
            "The tag <strong> is never closed in the second paragraph",
        ),
    ],
)
def test_broken_markup_is_reported_once(translation: str, reason: str) -> None:
    warnings = found(TWO_PARAGRAPHS, translation)

    assert [w for w in warnings if w[0] is WarningKind.MALFORMED_MARKUP] == [
        (WarningKind.MALFORMED_MARKUP, reason)
    ]


def test_unclosed_strong_from_the_original_is_malformed_and_nothing_else() -> None:
    assert [kind for kind, _ in found("<p><strong>a</strong></p>", "<p><strong>a</p>")] == [
        WarningKind.MALFORMED_MARKUP
    ]


def test_markup_already_broken_in_the_original_is_not_reported() -> None:
    assert found("<p><u>One</p>", "<p><u>Uno</p>") == []


def test_omitted_optional_end_tags_give_no_warning() -> None:
    assert found(TWO_PARAGRAPHS, "<p>Uno<p>Due") == []
    assert found("<ul><li>a</li><li>b</li></ul>", "<ul><li>a<li>b</ul>") == []


@pytest.mark.parametrize(
    "tag", ["p", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "table"]
)
def test_missing_or_added_block_is_reported(tag: str) -> None:
    block = f"<{tag}>x</{tag}>"

    assert [kind for kind, _ in found(block * 2, block)] == [WarningKind.BLOCK_STRUCTURE]
    assert [kind for kind, _ in found(block, block * 2)] == [WarningKind.BLOCK_STRUCTURE]


def test_missing_list_item_is_located() -> None:
    items = "<ul><li>a</li><li>b</li></ul>"

    assert found(items, "<ul><li>a</li></ul>") == [
        (WarningKind.BLOCK_STRUCTURE, "A list item is missing after the first list item")
    ]


def test_missing_line_break_is_located() -> None:
    assert found("<p>One</p><br><p>Two</p>", TWO_PARAGRAPHS) == [
        (WarningKind.INLINE_STRUCTURE, "A line break is missing after the first paragraph")
    ]
    assert found("<p>One<br>more</p>", "<p>Uno</p>") == [
        (WarningKind.INLINE_STRUCTURE, "A line break is missing in the first paragraph")
    ]


def test_location_follows_paragraphs_without_end_tags() -> None:
    assert found("<p>One<p>Two<br>", "<p>Uno<p>Due") == [
        (WarningKind.INLINE_STRUCTURE, "A line break is missing in the second paragraph")
    ]


@pytest.mark.parametrize("tag", ["b", "strong", "em", "i", "span"])
def test_missing_or_added_formatting_is_reported(tag: str) -> None:
    formatted = f"<p><{tag}>x</{tag}></p>"

    assert [kind for kind, _ in found(formatted, "<p>x</p>")] == [WarningKind.INLINE_STRUCTURE]
    assert [kind for kind, _ in found("<p>x</p>", formatted)] == [WarningKind.INLINE_STRUCTURE]


def test_moved_formatting_gives_no_warning() -> None:
    assert found("<p><b>warm</b> coat<br></p>", "<p>cappotto<br> <b>caldo</b></p>") == []


def test_tags_without_a_rule_give_no_warning() -> None:
    assert found(TWO_PARAGRAPHS, f'<div>{TWO_PARAGRAPHS}</div><img src="a">') == []


def test_different_words_give_no_warning() -> None:
    assert found(TWO_PARAGRAPHS, "<p>Uno</p><p>Due</p>") == []


def test_markup_inside_a_script_is_not_read_as_tags() -> None:
    script = "<script>if (a <b) {{ '<p>' }}</script>"

    assert found(f"{script}x", f"{script}y") == []


def test_warning_points_at_the_tag() -> None:
    original = "<p>One<br></p>"
    [warning] = compare_structure(original, "<p>Uno</p>")

    [span] = warning.original_spans
    assert original[span.start : span.end] == span.text == "<br>"
    assert warning.translation_spans == ()


def test_position_after_the_tenth_is_a_number() -> None:
    [(_, reason)] = found("<p>x</p>" * 10 + "<p>x<br></p>", "<p>x</p>" * 11)

    assert reason == "A line break is missing in paragraph 11"


def test_long_repetitive_markup_is_compared_quickly() -> None:
    started = perf_counter()
    warnings = compare_structure("<br>" * 2000, "<br><b></b>" * 2000)

    assert len(warnings) == 2000
    assert perf_counter() - started < 5


def test_only_markup_broken_beyond_the_original_is_reported() -> None:
    assert len(found("<p><u>One</p>", "<p><u>Uno</p><p><u>Due</p>")) == 2
    assert [kind for kind, _ in found("<u>One", "<u>Uno<u>")] == [WarningKind.MALFORMED_MARKUP]


def test_moved_and_missing_formatting_is_reported_only_as_missing() -> None:
    original = "<b>x</b><b>y</b><br><br>"

    assert [kind for kind, _ in found(original, "<br><br><b>x</b>")] == [
        WarningKind.INLINE_STRUCTURE
    ]


def test_missing_paragraph_after_one_without_an_end_tag_is_located() -> None:
    assert found("<p>One<p>Two", "<p>Uno") == [
        (WarningKind.BLOCK_STRUCTURE, "A paragraph is missing after the first paragraph")
    ]
