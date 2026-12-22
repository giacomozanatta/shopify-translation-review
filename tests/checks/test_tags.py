import pytest

from translation_review.checks.tags import (
    Comment,
    EndTag,
    Malformed,
    StartTag,
    Text,
    tokenize,
    visible_text,
)


def test_valid_markup_gives_tags_and_text_with_offsets() -> None:
    raw = '<p class="x">Warm <B>coat</B></p>'

    tokens = tokenize(raw)

    assert [type(token) for token in tokens] == [
        StartTag,
        Text,
        StartTag,
        Text,
        EndTag,
        EndTag,
    ]
    assert "".join(raw[token.start : token.end] for token in tokens) == raw
    first, _, bold, *_ = tokens
    assert isinstance(first, StartTag)
    assert first.name == "p"
    assert first.attributes == {"class": "x"}
    assert isinstance(bold, StartTag)
    assert bold.name == "b"


@pytest.mark.parametrize("raw", ['<p class="x"', "<b text", '<a href="x>', "</p", "<p class='x>"])
def test_incomplete_tag_is_malformed(raw: str) -> None:
    assert tokenize(raw) == [Malformed(0, len(raw))]


def test_malformed_tag_does_not_swallow_the_next_tag() -> None:
    raw = "<b text <i>x</i>"

    assert [type(token) for token in tokenize(raw)] == [Malformed, StartTag, Text, EndTag]


def test_comment_is_its_own_token_and_not_text() -> None:
    raw = "a<!-- 5 <b> kg -->b"

    assert [type(token) for token in tokenize(raw)] == [Text, Comment, Text]
    assert "5" not in visible_text(raw).text


def test_unclosed_comment_is_one_malformed_token_up_to_the_end() -> None:
    raw = "a<!-- 5 kg <!-- <b>x</b>"

    assert tokenize(raw) == [Text(0, 1), Malformed(1, len(raw))]


@pytest.mark.parametrize("raw", ["<br>", "<br/>", "<br />", '<img src="a">'])
def test_void_tags_expect_no_end_tag(raw: str) -> None:
    [token] = tokenize(raw)

    assert isinstance(token, StartTag)
    assert not token.expects_end_tag


def test_other_tags_expect_an_end_tag() -> None:
    [token] = tokenize("<strong>")

    assert isinstance(token, StartTag)
    assert token.expects_end_tag


@pytest.mark.parametrize("raw", ["size < 40", "<40", "a < b > c", "<"])
def test_less_than_sign_in_plain_text_stays_text(raw: str) -> None:
    assert tokenize(raw) == [Text(0, len(raw))]


def test_attribute_values_are_unescaped() -> None:
    [token] = tokenize('<a href="/?a=1&amp;b=2" data-x=y hidden>')

    assert isinstance(token, StartTag)
    assert token.attributes == {"href": "/?a=1&b=2", "data-x": "y", "hidden": ""}


def test_visible_text_maps_offsets_back_to_the_raw_text() -> None:
    raw = "<p>Warm&nbsp;<b>wool</b> coat</p>"
    visible = visible_text(raw)
    start = visible.text.index("wool")

    span = visible.span(start, start + len("wool coat"))

    assert span.text == "wool coat"
    assert raw[span.start : span.end] == "wool</b> coat"


def test_visible_text_keeps_blocks_apart_and_inline_tags_together() -> None:
    assert visible_text("<li>5</li><li>1<b>0</b></li>").text.split("\n") == [
        "",
        "5",
        "",
        "10",
        "",
    ]


def test_script_and_style_content_is_not_visible() -> None:
    raw = "a<script>var x = 5</script>b<style>p { margin: 3cm }</style>"

    assert visible_text(raw).text.split() == ["a", "b"]
