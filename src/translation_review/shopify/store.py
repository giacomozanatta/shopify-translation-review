import time
from collections.abc import Callable
from typing import Any

from translation_review.catalogue import (
    Catalogue,
    Field,
    Locale,
    ProductText,
    Source,
    Translation,
    TranslationKey,
)
from translation_review.log import Version
from translation_review.shopify.client import ShopifyClient
from translation_review.shopify.operations import (
    read_product,
    read_products,
    register_translations,
    remove_translation,
)
from translation_review.stores import StoreError

# Reading a large store takes several requests, too slow to repeat for every page view.
_READ_AGAIN_AFTER_SECONDS = 300


class ShopifyStore:
    """The titles and descriptions of a store's products, with their translations."""

    def __init__(
        self,
        client: ShopifyClient,
        protected_names: tuple[str, ...],
        now: Callable[[], float] = time.monotonic,
    ) -> None:
        self._client = client
        self._protected_names = protected_names
        self._now = now
        self._products: dict[str, dict[str, Any]] = {}
        self._read_at: float | None = None

    def catalogue(self) -> Catalogue:
        if self._read_at is None or self._now() - self._read_at >= _READ_AGAIN_AFTER_SECONDS:
            self.sync()
        return self._as_catalogue()

    def sync(self) -> None:
        """Read the whole store now."""
        self._products = {product["resourceId"]: product for product in read_products(self._client)}
        self._read_at = self._now()

    def refresh(self, product_id: str) -> None:
        product = read_product(self._client, product_id)
        if product is None:
            self._products.pop(product_id, None)
        else:
            self._products[product_id] = product

    def register(self, key: TranslationKey, version: Version) -> None:
        content = self._products[key.product_id]["translatableContent"]
        [digest] = [entry["digest"] for entry in content if entry["key"] == key.field.value]
        saved = {"key": key.field.value, "value": version.value, "source": version.source}
        register_translations(
            self._client,
            key.product_id,
            [saved | {"locale": key.locale, "translatableContentDigest": digest}],
        )
        self._replace(key, [saved | {"outdated": False}])

    def remove(self, key: TranslationKey) -> None:
        remove_translation(self._client, key.product_id, key.field.value, key.locale)
        self._replace(key, [])

    def _replace(self, key: TranslationKey, entries: list[dict[str, Any]]) -> None:
        """Show a write that the store accepted, without reading the product again."""
        product = self._products[key.product_id]
        others = [entry for entry in product[key.locale] if entry["key"] != key.field.value]
        product[key.locale] = others + entries

    def _as_catalogue(self) -> Catalogue:
        texts: list[ProductText] = []
        translations: list[Translation] = []
        for position, product in enumerate(self._products.values()):
            fields = _texts(product, position)
            texts += fields.values()
            for locale in (Locale.IT, Locale.NL):
                translations += [
                    Translation(
                        fields[entry["key"]],
                        locale,
                        entry["value"] or "",
                        _source(entry["source"]),
                        entry["outdated"],
                    )
                    for entry in product[locale]
                    if entry["key"] in fields
                ]
        return Catalogue(tuple(texts), tuple(translations), self._protected_names)


def _texts(product: dict[str, Any], position: int) -> dict[str, ProductText]:
    """The texts that are not empty, by their key in the store."""
    content = {entry["key"]: entry for entry in product["translatableContent"]}
    title = content[Field.TITLE.value]["value"]
    return {
        field.value: ProductText(
            product["resourceId"], title, position, field, entry["value"], entry["digest"]
        )
        for field in Field
        if (entry := content.get(field.value)) and entry["value"]
    }


def _source(name: str) -> Source:
    try:
        return Source(name)
    except ValueError:
        raise StoreError(f"The store has an unknown translation source: {name}") from None
