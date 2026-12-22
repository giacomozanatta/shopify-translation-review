from translation_review.checks.warnings import Span
from translation_review.web.highlights import segments


def span(start: int, end: int) -> Span:
    return Span(start, end, "")


def test_text_is_split_around_the_marked_words() -> None:
    assert list(segments("a bc d", [span(2, 4)])) == [("a ", False), ("bc", True), (" d", False)]


def test_text_without_marks_stays_whole() -> None:
    assert list(segments("abc", [])) == [("abc", False)]


def test_overlapping_and_repeated_marks_show_every_letter_once() -> None:
    pieces = list(segments("abcdef", [span(3, 5), span(1, 4), span(1, 2), span(3, 5)]))

    assert pieces == [("a", False), ("bcde", True), ("f", False)]


def test_marks_at_both_ends_leave_no_empty_pieces() -> None:
    assert list(segments("abcd", [span(0, 1), span(3, 4)])) == [
        ("a", True),
        ("bc", False),
        ("d", True),
    ]
