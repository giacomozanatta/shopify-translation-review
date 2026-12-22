from translation_review.catalogue import Field
from translation_review.web.changes import Part, changes


def shown(before: str, after: str, field: Field = Field.DESCRIPTION) -> str:
    write = {Part.SAME: "{}", Part.REMOVED: "[-{}]", Part.ADDED: "[+{}]", Part.GAP: "…"}
    return " ".join(write[part].format(text) for text, part in changes(field, before, after))


def test_only_the_changed_words_are_shown_with_a_few_around_them() -> None:
    before = "<p>one two three four five six</p><p>seven eight 2,2 kg nine ten eleven twelve</p>"

    assert shown(before, before.replace("2,2", "1")) == (
        "… six seven eight [-2,2] [+1] kg nine ten …"
    )


def test_distant_changes_are_separated() -> None:
    before = "a b c d e f g h i j k l"

    assert shown(before, "A b c d e f g h i j k L") == "[-a] [+A] b c d … i j k [-l] [+L]"


def test_added_and_removed_words() -> None:
    assert shown("a b", "a new b") == "a [+new] b"
    assert shown("a old b", "a b") == "a [-old] b"


def test_a_change_of_the_html_alone_is_shown_in_the_html() -> None:
    assert shown("<p>a <b>b</b></p>", "<p>a b</p>") == "<p> a [-<b>] b [-</b>] </p>"


def test_a_title_is_compared_as_written() -> None:
    assert shown("Salt &amp; pepper", "Salt & pepper", Field.TITLE) == "Salt [-&amp;] [+&] pepper"


def test_a_change_of_spaces_alone_still_shows_something() -> None:
    assert shown("a  b", "a b") == "[-a  b] [+a b]"
