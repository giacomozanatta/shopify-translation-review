from typing import Any

import pytest

from translation_review.catalogue import Field, Locale, Source
from translation_review.sample_data import SampleDataError, load_catalogue, parse_catalogue


def product(**body: object) -> dict[str, Any]:
    return {
        "handle": "warm-coat",
        "vendor": "Nordvik",
        "title": {"en": "Warm Coat", "translations": {"it": {"value": "Cappotto", "labels": []}}},
        "body_html": {"en": "Weighs 1 kg", "translations": {}} | body,
    }


def sample(**body: object) -> dict[str, Any]:
    return {"protected_names": ["Nordvik"], "products": [product(**body)]}


def test_shipped_file_loads() -> None:
    catalogue = load_catalogue()

    assert catalogue.translations
    assert catalogue.protected_names
    assert any(catalogue.labels.values())


def test_source_defaults_to_automatic() -> None:
    [title] = parse_catalogue(sample()).translations

    assert title.source is Source.AUTO_TRANSLATED
    assert not title.outdated


def test_declared_source_and_labels_are_kept() -> None:
    entry = {"value": "Pesa 2 kg", "source": "MANUAL", "labels": ["QUANTITY_MISMATCH"]}
    catalogue = parse_catalogue(sample(translations={"nl": entry}))
    body = catalogue.translations[-1]

    assert body.source is Source.MANUAL
    assert catalogue.labels[body.key] == ("QUANTITY_MISMATCH",)


def test_omitted_locale_is_a_missing_translation() -> None:
    catalogue = parse_catalogue(sample())

    assert [text.field for text in catalogue.texts] == [Field.TITLE, Field.DESCRIPTION]
    assert [(t.text.field, t.locale) for t in catalogue.translations] == [(Field.TITLE, Locale.IT)]


def test_updated_original_replaces_the_text_and_marks_its_translations_outdated() -> None:
    catalogue = parse_catalogue(
        sample(translations={"it": {"value": "Pesa 1 kg"}}, updated_en="Weighs 2 kg")
    )
    title, body = catalogue.translations

    assert body.text.value == "Weighs 2 kg"
    assert body.outdated
    assert not title.outdated


@pytest.mark.parametrize(
    ("translations", "unknown"),
    [
        ({"fr": {"value": "Pèse 1 kg"}}, "fr"),
        ({"en": {"value": "Weighs 1 kg"}}, "en"),
        ({"it": {"value": "Pesa 1 kg", "source": "ROBOT"}}, "ROBOT"),
        ({"it": {"value": "Pesa 1 kg", "labels": ["TYPO"]}}, "TYPO"),
    ],
)
def test_unknown_locale_source_or_label_is_rejected_naming_the_product(
    translations: dict[str, Any], unknown: str
) -> None:
    with pytest.raises(SampleDataError, match=f"warm-coat.*{unknown}"):
        parse_catalogue(sample(translations=translations))


def test_unknown_field_is_rejected_naming_the_product() -> None:
    data = sample()
    data["products"][0]["seo_title"] = {"en": "Coat", "translations": {}}

    with pytest.raises(SampleDataError, match=r"warm-coat.*seo_title"):
        parse_catalogue(data)


def test_missing_field_is_rejected_naming_the_product() -> None:
    data = sample()
    del data["products"][0]["body_html"]

    with pytest.raises(SampleDataError, match=r"warm-coat.*body_html"):
        parse_catalogue(data)


def test_original_can_be_loaded_as_it_was_before_its_update() -> None:
    data = sample(translations={"it": {"value": "Pesa 1 kg"}}, updated_en="Weighs 2 kg")

    body = parse_catalogue(data, apply_updates=False).translations[-1]

    assert body.text.value == "Weighs 1 kg"
    assert not body.outdated
