from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from translation_review.catalogue import Catalogue, Field, Locale, Translation, TranslationKey
from translation_review.decisions import Decisions, StoreDecisions
from translation_review.log import Log, Version
from translation_review.sample_data import parse_catalogue
from translation_review.stores import SampleStore

WRONG_WEIGHT = TranslationKey("coat", Field.DESCRIPTION, Locale.IT)
NO_WARNINGS = TranslationKey("coat", Field.TITLE, Locale.IT)
OUTDATED = TranslationKey("boots", Field.DESCRIPTION, Locale.IT)
WITH_SCRIPT = TranslationKey("boots", Field.DESCRIPTION, Locale.NL)


def find(catalogue: Catalogue, key: TranslationKey) -> Translation | None:
    return next((t for t in catalogue.translations if t.key == key), None)


class EditableStore:
    """A store in memory that accepts writes. Someone else may change live at any time."""

    def __init__(self, catalogue: Catalogue) -> None:
        self.live = self._read = catalogue
        self.writes: list[tuple[TranslationKey, Version | None]] = []
        self.on_write: Callable[[], None] = lambda: None

    def catalogue(self) -> Catalogue:
        return self._read

    def refresh(self, product_id: str) -> None:
        self._read = self.live

    def register(self, key: TranslationKey, version: Version) -> None:
        self._write(key, version)

    def remove(self, key: TranslationKey) -> None:
        self._write(key, None)

    def _write(self, key: TranslationKey, version: Version | None) -> None:
        self.on_write()
        self.writes.append((key, version))
        kept = tuple(t for t in self.live.translations if t.key != key)
        if version is not None:
            [text] = [
                t for t in self.live.texts if (t.product_id, t.field) == (key.product_id, key.field)
            ]
            # Like Shopify, which marks every write as up to date.
            kept += (Translation(text, key.locale, version.value, version.source, outdated=False),)
        self.live = self._read = replace(self.live, translations=kept)


@pytest.fixture
def catalogue() -> Catalogue:
    return parse_catalogue(
        {
            "protected_names": ["Nordvik"],
            "products": [
                {
                    "handle": "coat",
                    "vendor": "Nordvik",
                    "title": {
                        "en": "Warm Coat",
                        "translations": {
                            "it": {"value": "Cappotto caldo"},
                            "nl": {"value": "Warme jas", "source": "UNKNOWN"},
                        },
                    },
                    "body_html": {
                        "en": "<p>Weighs 2.2 lb</p>",
                        "translations": {
                            "it": {"value": "<p>Pesa 2,2 kg</p>"},
                            "nl": {"value": "<p>Weegt 9 kg</p>", "source": "MANUAL"},
                        },
                    },
                },
                {
                    "handle": "boots",
                    "vendor": "Nordvik",
                    "title": {"en": "Boots", "translations": {}},
                    "body_html": {
                        "en": "<p>Dry</p>",
                        "updated_en": "<p>Dry and warm</p>",
                        "translations": {
                            "it": {"value": "<p>Asciutti</p>"},
                            "nl": {"value": "<p>Droog</p><script>alert(1)</script>"},
                        },
                    },
                },
            ],
        }
    )


@pytest.fixture
def log(tmp_path: Path) -> Log:
    return Log(tmp_path / "log.sqlite3")


@pytest.fixture
def decisions(catalogue: Catalogue, log: Log) -> Decisions:
    return Decisions(SampleStore(catalogue), log)


@pytest.fixture
def editable(catalogue: Catalogue) -> EditableStore:
    return EditableStore(catalogue)


@pytest.fixture
def writing(editable: EditableStore, log: Log) -> StoreDecisions:
    return StoreDecisions(editable, log)
