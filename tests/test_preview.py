import pytest

from translation_review.checks.warnings import Span
from translation_review.web.preview import Kind, points_inside_tags, preview


def shown(raw: str, *spans: tuple[int, int]) -> str:
    """The pieces as compact text: [p]words[/p], with *marks* and | for a line break."""
    write = {
        Kind.TEXT: "{}",
        Kind.MARK: "*{}*",
        Kind.OPEN: "[{}]",
        Kind.CLOSE: "[/{}]",
        Kind.HEADING: "[heading {}]",
        Kind.BREAK: "|",
    }
    marks = [Span(start, end, "") for start, end in spans]
    return "".join(write[kind].format(value) for kind, value in preview(raw, marks))


def test_formatting_is_kept() -> None:
    raw = (
        "<h3>Care</h3><p>Wash <b>cold</b><br>Dry <em>flat</em></p><ul><li>One</li><li>Two</li></ul>"
    )

    assert shown(raw) == (
        "[heading p]Care[/p][p]Wash [b]cold[/b]|Dry [em]flat[/em][/p]"
        "[ul][li]One[/li][li]Two[/li][/ul]"
    )


def test_table_is_kept_and_its_sections_are_left_out() -> None:
    raw = "<table><thead><tr><th>Size</th></tr></thead><tbody><tr><td>M</td></tr></tbody></table>"

    assert shown(raw) == ("[table][tr][th]Size[/th][/tr][tr][td]M[/td][/tr][/table]")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ('<p onclick="steal()" style="color:red" class="x">a</p>', "[p]a[/p]"),
        ('<p><a href="javascript:steal()">a</a></p>', "[p]a[/p]"),
        ("<p>a</p><script>steal()</script>", "[p]a[/p]"),
        ("<p>a</p><SCRIPT>steal()", "[p]a[/p]"),
        ("<style>p { color: red }</style><p>a</p>", "[p]a[/p]"),
        ('<p>a<img src="x" onerror="steal()"></p>', "[p]a[/p]"),
        ("<p>a<!-- hidden --></p>", "[p]a[/p]"),
        ("<P><B>a</B></P>", "[p][b]a[/b][/p]"),
        ("<svg onload=steal()></svg><p>a</p>", "[p]a[/p]"),
    ],
)
def test_nothing_else_from_the_store_gets_through(raw: str, expected: str) -> None:
    assert shown(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("<p>a<p>b", "[p]a[/p][p]b[/p]"),
        ("<p><b>a</p>b", "[p][b]a[/b][/p]b"),
        ("</p></div></ul>a", "a"),
        ("<ul><li>a<li>b</ul>", "[ul][li]a[/li][li]b[/li][/ul]"),
        ("<ul><li>a<ul><li>b</li></ul></li></ul>", "[ul][li]a[ul][li]b[/li][/ul][/li][/ul]"),
        ("<p>a<ul><li>b</li></ul>", "[p]a[/p][ul][li]b[/li][/ul]"),
        ("<li>a</li>", "[p]a[/p]"),
        ("<td>a</td>", "a"),
        ("<table>a</table>", "[table][tr][td]a[/td][/tr][/table]"),
        ("<ul><li>a</b></li></ul>", "[ul][li]a[/li][/ul]"),
        ("<p>a</p><p b c", "[p]a[/p]<p b c"),
    ],
)
def test_broken_markup_is_closed_in_order(raw: str, expected: str) -> None:
    assert shown(raw) == expected


def test_texts_in_separate_blocks_do_not_run_together() -> None:
    assert shown("<div>a</div><div>b</div>") == "a|b"
    assert shown("<div><p>a</p></div><div><p>b</p></div>") == "[p]a[/p][p]b[/p]"


def test_every_element_is_closed_even_when_deeply_nested() -> None:
    pieces = list(preview("<b>" * 3000 + "a", []))

    opened = [value for kind, value in pieces if kind is Kind.OPEN]
    closed = [value for kind, value in pieces if kind is Kind.CLOSE]
    assert opened == closed == ["b"] * 3000


def test_characters_written_as_codes_are_read_once() -> None:
    assert shown("<p>Salt &amp; &amp;lt;b&amp;gt; &lt;i&gt;</p>") == "[p]Salt & &lt;b&gt; <i>[/p]"


def test_highlights_are_kept_across_tags() -> None:
    raw = "<p>Weighs <b>2</b> kg now</p>"

    assert shown(raw, (raw.index("2"), raw.index(" now"))) == ("[p]Weighs [b]*2*[/b]* kg* now[/p]")


def test_spans_that_only_the_source_can_show_are_noticed() -> None:
    raw = '<p><a href="{x}">a 2 kg</a></p>'

    assert points_inside_tags(raw, [Span(12, 15, "{x}")])
    assert not points_inside_tags(raw, [Span(raw.index("2"), raw.index("</a>"), "2 kg")])
    assert not points_inside_tags(raw, [])
