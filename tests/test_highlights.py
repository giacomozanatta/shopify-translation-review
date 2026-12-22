from translation_review.checks.warnings import Span
from translation_review.web.highlights import Style, segments


def span(start: int, end: int) -> Span:
    return Span(start, end, "")


def test_text_is_split_around_the_marked_words() -> None:
    assert list(segments("a bc d", [span(2, 4)])) == [
        ("a ", Style.TEXT),
        ("bc", Style.MARK),
        (" d", Style.TEXT),
    ]


def test_text_without_marks_stays_whole() -> None:
    assert list(segments("abc", [])) == [("abc", Style.TEXT)]


def test_overlapping_and_repeated_marks_show_every_letter_once() -> None:
    pieces = list(segments("abcdef", [span(3, 5), span(1, 4), span(1, 2), span(3, 5)]))

    assert pieces == [("a", Style.TEXT), ("bcde", Style.MARK), ("f", Style.TEXT)]


def test_marks_at_both_ends_leave_no_empty_pieces() -> None:
    assert list(segments("abcd", [span(0, 1), span(3, 4)])) == [
        ("a", Style.MARK),
        ("bc", Style.TEXT),
        ("d", Style.MARK),
    ]


def test_tags_are_told_apart_from_words() -> None:
    assert list(segments("<p>a<br></p>", [])) == [
        ("<p>", Style.TAG),
        ("a", Style.TEXT),
        ("<br>", Style.TAG),
        ("</p>", Style.TAG),
    ]


def test_a_marked_tag_stays_marked() -> None:
    assert list(segments("<p><b>a", [span(3, 6)])) == [
        ("<p>", Style.TAG),
        ("<b>", Style.MARK),
        ("a", Style.TEXT),
    ]


def test_a_mark_inside_a_tag_leaves_the_rest_of_the_tag() -> None:
    assert list(segments('<a href="{x}">', [span(9, 12)])) == [
        ('<a href="', Style.TAG),
        ("{x}", Style.MARK),
        ('">', Style.TAG),
    ]


def test_a_broken_tag_is_shown_as_words_because_it_may_contain_some() -> None:
    assert list(segments("<p a warm coat", [])) == [("<p a warm coat", Style.TEXT)]
