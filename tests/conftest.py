from pathlib import Path

import pytest

from translation_review.catalogue import Catalogue, Field, Locale, Translation, TranslationKey
from translation_review.decisions import Decisions
from translation_review.log import Log
from translation_review.sample_data import parse_catalogue
from translation_review.stores import SampleStore

WRONG_WEIGHT = TranslationKey("coat", Field.DESCRIPTION, Locale.IT)
NO_WARNINGS = TranslationKey("coat", Field.TITLE, Locale.IT)
OUTDATED = TranslationKey("boots", Field.DESCRIPTION, Locale.IT)
WITH_SCRIPT = TranslationKey("boots", Field.DESCRIPTION, Locale.NL)


def find(catalogue: Catalogue, key: TranslationKey) -> Translation | None:
    return next((t for t in catalogue.translations if t.key == key), None)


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
