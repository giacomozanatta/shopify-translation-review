from dataclasses import replace

import pytest

from conftest import NO_WARNINGS, OUTDATED, WITH_SCRIPT, WRONG_WEIGHT, find
from translation_review.catalogue import (
    Catalogue,
    Field,
    Locale,
    ProductText,
    Source,
    Translation,
)
from translation_review.checks.warnings import WarningKind
from translation_review.review import fingerprint, missing, queue


def translated(
    original: str,
    value: str,
    position: int = 0,
    field: Field = Field.DESCRIPTION,
    locale: Locale = Locale.IT,
) -> Translation:
    text = ProductText(f"product-{position}", "Product", position, field, original, "digest")
    return Translation(text, locale, value, Source.AUTO_TRANSLATED, outdated=False)


def ordered(*translations: Translation) -> list[Translation]:
    return [item.translation for item in queue(Catalogue((), translations, ()))]


def test_queue_holds_only_automatic_translations_when_no_other_is_outdated(
    catalogue: Catalogue,
) -> None:
    keys = {item.translation.key for item in queue(catalogue)}

    assert keys == {WRONG_WEIGHT, NO_WARNINGS, OUTDATED, WITH_SCRIPT}


@pytest.mark.parametrize("source", list(Source))
def test_outdated_translation_is_in_the_queue_whatever_its_origin(source: Source) -> None:
    current = replace(translated("Dry", "Asciutti"), source=source)
    outdated = replace(current, outdated=True)

    [item] = queue(Catalogue((), (outdated,), ()))

    assert item.translation == outdated
    assert [warning.kind for warning in item.warnings] == [WarningKind.OUTDATED]
    listed = queue(Catalogue((), (current,), ()))
    assert len(listed) == (1 if source is Source.AUTO_TRANSLATED else 0)


def test_highest_severity_comes_before_a_larger_number_of_warnings() -> None:
    two_low = translated("a<br>b<br>c", "a b c", position=0)
    one_high = translated("Weighs 2 kg", "Pesa 3 kg", position=1)

    assert ordered(two_low, one_high) == [one_high, two_low]


def test_more_warnings_come_first_when_severity_is_equal() -> None:
    one = translated("Weighs 2 kg", "Pesa 3 kg", position=0)
    two = translated("Weighs 2 kg, 50% wool", "Pesa 3 kg, 60% lana", position=1)

    assert ordered(one, two) == [two, one]


def test_equal_risk_is_ordered_by_product_then_field_then_language() -> None:
    expected = [
        translated("Coat", "Cappotto", position=0, field=Field.TITLE),
        translated("Coat", "Jas", position=0, field=Field.TITLE, locale=Locale.NL),
        translated("Warm", "Caldo", position=0),
        translated("Boots", "Stivali", position=1, field=Field.TITLE),
        translated("Dry", "Asciutti", position=10),
    ]

    assert ordered(*reversed(expected)) == expected


def test_translations_without_warnings_come_last(catalogue: Catalogue) -> None:
    counts = [len(item.warnings) for item in queue(catalogue)]

    assert counts[-1] == 0
    assert 0 not in counts[:-1]


def test_fingerprint_changes_with_original_translation_source_and_outdated_mark() -> None:
    shown = translated("Coat", "Cappotto")
    changed = [
        replace(shown, text=replace(shown.text, value="Coats")),
        replace(shown, value="Cappotti"),
        replace(shown, value=""),
        replace(shown, source=Source.MANUAL),
        replace(shown, outdated=True),
    ]

    assert len({fingerprint(translation) for translation in [shown, *changed]}) == 6
    assert fingerprint(shown) == fingerprint(replace(shown))


def test_fingerprint_tells_apart_text_moved_between_original_and_translation() -> None:
    assert fingerprint(translated("ab", "c")) != fingerprint(translated("a", "bc"))


def test_queue_item_carries_the_fingerprint_of_what_is_shown(catalogue: Catalogue) -> None:
    [item] = [item for item in queue(catalogue) if item.translation.key == WRONG_WEIGHT]

    shown = find(catalogue, WRONG_WEIGHT)
    assert shown is not None
    assert item.fingerprint == fingerprint(shown)


def test_missing_texts_are_listed_by_product_field_and_language(catalogue: Catalogue) -> None:
    assert [(m.text.product_id, m.text.field, m.locale) for m in missing(catalogue)] == [
        ("boots", Field.TITLE, Locale.IT),
        ("boots", Field.TITLE, Locale.NL),
    ]

    nothing_translated = replace(catalogue, translations=())
    assert [(m.text.product_id, m.text.field, m.locale) for m in missing(nothing_translated)] == [
        (product, field, locale)
        for product in ("coat", "boots")
        for field in (Field.TITLE, Field.DESCRIPTION)
        for locale in (Locale.IT, Locale.NL)
    ]


def test_empty_translation_is_not_missing(catalogue: Catalogue) -> None:
    emptied = tuple(replace(t, value="") for t in catalogue.translations)

    assert missing(replace(catalogue, translations=emptied)) == missing(catalogue)


def test_language_that_is_not_enabled_has_no_missing_texts(catalogue: Catalogue) -> None:
    assert {m.locale for m in missing(replace(catalogue, languages=(Locale.IT,)))} == {Locale.IT}
