from translation_review.catalogue import Field, Locale, ProductText, Source, Translation
from translation_review.checks import check_translation
from translation_review.checks.warnings import WarningKind


def kinds(
    original: str, value: str, field: Field = Field.DESCRIPTION, outdated: bool = False
) -> list[WarningKind]:
    text = ProductText("coat", "Coat", 0, field, original, "digest")
    translation = Translation(text, Locale.IT, value, Source.AUTO_TRANSLATED, outdated)
    return [warning.kind for warning in check_translation(translation, ("Nordvik",))]


def test_empty_translation_gives_only_the_empty_warning() -> None:
    assert kinds("<p>Nordvik coat, 2 kg</p>", "", outdated=True) == [WarningKind.EMPTY]
    assert kinds("<p>Nordvik coat, 2 kg</p>", " \n\N{NO-BREAK SPACE}") == [WarningKind.EMPTY]


def test_markup_without_any_text_is_empty() -> None:
    assert WarningKind.EMPTY in kinds("<p>Warm</p>", "<p>&nbsp;</p>")


def test_text_replaced_by_a_script_is_empty_and_unsafe() -> None:
    assert set(kinds("Warm", "<script>x</script>")) == {
        WarningKind.EMPTY,
        WarningKind.UNSAFE_MARKUP,
    }


def test_description_identical_to_the_original_is_reported() -> None:
    assert kinds("Warm coat", "Warm coat") == [WarningKind.IDENTICAL]


def test_identical_title_gives_no_warning() -> None:
    assert kinds("Warm coat", "Warm coat", Field.TITLE) == []


def test_text_that_is_only_a_protected_name_may_stay_identical() -> None:
    assert kinds("<p>Nordvik</p>", "<p>Nordvik</p>") == []


def test_length_outside_half_to_twice_the_original_is_unusual() -> None:
    original = "a" * 20

    assert kinds(original, "b" * 9) == [WarningKind.UNUSUAL_LENGTH]
    assert kinds(original, "b" * 10) == []
    assert kinds(original, "b" * 40) == []
    assert kinds(original, "b" * 41) == [WarningKind.UNUSUAL_LENGTH]


def test_length_of_short_originals_is_not_checked() -> None:
    assert kinds("a" * 19, "b") == []


def test_markup_and_repeated_spaces_do_not_count_as_length() -> None:
    assert kinds("<p>" + "a" * 20 + "</p>", "<p>" + "b" * 10 + " " * 60 + "</p>") == []


def test_outdated_translation_is_reported() -> None:
    assert kinds("Warm coat", "Cappotto", outdated=True) == [WarningKind.OUTDATED]
