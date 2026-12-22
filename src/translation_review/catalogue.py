from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum, StrEnum


class Source(StrEnum):
    """Who made a translation, in the store's own words."""

    AUTO_TRANSLATED = "AUTO_TRANSLATED"
    MANUAL = "MANUAL"
    UNKNOWN = "UNKNOWN"


class Field(Enum):
    """A translatable product field, by its key in the store. Titles come first."""

    TITLE = "title"
    DESCRIPTION = "body_html"


class Locale(StrEnum):
    EN = "en"
    IT = "it"
    NL = "nl"


TRANSLATION_LANGUAGES = (Locale.IT, Locale.NL)


@dataclass(frozen=True)
class ProductText:
    product_id: str
    product_title: str
    position: int
    field: Field
    value: str
    digest: str


@dataclass(frozen=True)
class TranslationKey:
    product_id: str
    field: Field
    locale: Locale


@dataclass(frozen=True)
class Translation:
    text: ProductText
    locale: Locale
    value: str
    source: Source
    outdated: bool

    @property
    def key(self) -> TranslationKey:
        return TranslationKey(self.text.product_id, self.text.field, self.locale)


@dataclass(frozen=True)
class Catalogue:
    """Product texts and translations as read at one moment.

    Labels are the errors known to be in a translation; only the sample data has them. Product pages
    are the addresses that customers can open, by product and language. Languages are those that
    every text should have a translation in.
    """

    texts: tuple[ProductText, ...]
    translations: tuple[Translation, ...]
    protected_names: tuple[str, ...]
    labels: Mapping[TranslationKey, tuple[str, ...]] = field(default_factory=dict)
    product_pages: Mapping[tuple[str, Locale], str] = field(default_factory=dict)
    languages: tuple[Locale, ...] = TRANSLATION_LANGUAGES
