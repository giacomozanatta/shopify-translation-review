import json
from collections.abc import Collection, Iterable, Iterator
from dataclasses import asdict
from datetime import datetime
from hashlib import sha256
from importlib.resources import files
from typing import Any

from translation_review.ai.check import AiResult
from translation_review.ai.drafts import Draft
from translation_review.ai.results import RecordedResults
from translation_review.catalogue import (
    Catalogue,
    Field,
    Locale,
    ProductText,
    Source,
    Translation,
    TranslationKey,
)
from translation_review.checks.warnings import WarningKind

# Errors that no check looks for: finding them needs an understanding of the text.
_ERRORS_OF_MEANING = frozenset({"MATERIAL_SWAP", "MEANING"})
_LABELS = _ERRORS_OF_MEANING | frozenset(WarningKind)
_TRANSLATED_LOCALES = frozenset({Locale.IT, Locale.NL})
_PRODUCT_KEYS = frozenset({"handle", "vendor"} | {field.value for field in Field})


class SampleDataError(Exception):
    pass


def load_catalogue(apply_updates: bool = True) -> Catalogue:
    return parse_catalogue(_read("products.json"), apply_updates)


def load_ai_results() -> RecordedResults:
    """What the AI check found in the sample translations, and in the drafts that correct them."""
    entries = _read("ai_results.json") + _read("ai_drafts.json")["results"]
    return RecordedResults(AiResult(**_with_date(entry)) for entry in entries)


def load_drafts() -> list[Draft]:
    return [Draft(**_with_date(entry)) for entry in _read("ai_drafts.json")["drafts"]]


def as_record(entry: AiResult | Draft) -> dict[str, Any]:
    return asdict(entry) | {"created_at": entry.created_at.isoformat()}


def _with_date(entry: dict[str, Any]) -> dict[str, Any]:
    return entry | {"created_at": datetime.fromisoformat(entry["created_at"])}


def _read(name: str) -> Any:  # noqa: ANN401
    return json.loads(files(__package__).joinpath(name).read_text(encoding="utf-8"))


def parse_catalogue(data: dict[str, Any], apply_updates: bool = True) -> Catalogue:
    """Updates change an original after its translation, which makes the translation outdated."""
    texts: list[ProductText] = []
    translations: list[Translation] = []
    labels: dict[TranslationKey, tuple[str, ...]] = {}
    for position, product in enumerate(data["products"]):
        try:
            _reject_unknown("field", product, _PRODUCT_KEYS)
            for field in Field:
                text, outdated = _text(product, position, field, apply_updates)
                texts.append(text)
                for translation, expected in _translations(
                    text, outdated, product[field.value]["translations"]
                ):
                    translations.append(translation)
                    labels[translation.key] = expected
        except KeyError as error:
            raise SampleDataError(f"{product.get('handle')}: {error} is missing") from error
        except ValueError as error:
            raise SampleDataError(f"{product.get('handle')}: {error}") from error
    return Catalogue(tuple(texts), tuple(translations), tuple(data["protected_names"]), labels)


def _text(
    product: dict[str, Any], position: int, field: Field, apply_updates: bool
) -> tuple[ProductText, bool]:
    updated = product[field.value].get("updated_en") if apply_updates else None
    value = product[field.value]["en"] if updated is None else updated
    digest = sha256(value.encode()).hexdigest()
    text = ProductText(product["handle"], product["title"]["en"], position, field, value, digest)
    return text, updated is not None


def _translations(
    text: ProductText, outdated: bool, entries: dict[str, Any]
) -> Iterator[tuple[Translation, tuple[str, ...]]]:
    _reject_unknown("locale", entries, _TRANSLATED_LOCALES)
    for locale, entry in entries.items():
        labels = tuple(entry.get("labels", ()))
        _reject_unknown("label", labels, _LABELS)
        source = Source(entry.get("source", Source.AUTO_TRANSLATED))
        yield Translation(text, Locale(locale), entry["value"], source, outdated), labels


def _reject_unknown(what: str, found: Iterable[str], known: Collection[str]) -> None:
    unknown = sorted(set(found) - set(known))
    if unknown:
        raise ValueError(f"unknown {what} {', '.join(unknown)}")
