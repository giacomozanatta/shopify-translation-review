"""GraphQL documents, named after the operation they call."""

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

from translation_review.shopify.client import ShopifyClient

DEMO_TAG = "translation-review-demo"

_SOURCE_VALUES = """
query { __type(name: "TranslationSource") { enumValues { name } } }
"""
_LOCALES = """
query { shopLocales { locale primary } }
"""
_LOCALE_VISIBILITY = """
query { shopLocales { locale published } }
"""
_ONLINE_PAGES = """
query ($after: String) {
  products(first: 250, after: $after) {
    nodes { id status publishedAt onlineStoreUrl onlineStorePreviewUrl }
    pageInfo { hasNextPage endCursor }
  }
}
"""
_CREATE_PRODUCT = """
mutation ($product: ProductCreateInput!) {
  productCreate(product: $product) { product { id } userErrors { field message } }
}
"""
_UPDATE_PRODUCT = """
mutation ($product: ProductUpdateInput!) {
  productUpdate(product: $product) { product { id } userErrors { field message } }
}
"""
_DELETE_PRODUCT = """
mutation ($input: ProductDeleteInput!) {
  productDelete(input: $input) { deletedProductId userErrors { field message } }
}
"""
_REGISTER = """
mutation ($id: ID!, $translations: [TranslationInput!]!) {
  translationsRegister(resourceId: $id, translations: $translations) {
    userErrors { code field message }
  }
}
"""
_REMOVE = """
mutation ($id: ID!, $keys: [String!]!, $locales: [String!]!) {
  translationsRemove(resourceId: $id, translationKeys: $keys, locales: $locales) {
    userErrors { code field message }
  }
}
"""
_PRODUCT_TEXTS = """
fragment ProductTexts on TranslatableResource {
  resourceId
  translatableContent { key value digest }
  it: translations(locale: "it") { key value source outdated }
  nl: translations(locale: "nl") { key value source outdated }
}
"""
_READ_PRODUCT = f"""
query ($id: ID!) {{ translatableResource(resourceId: $id) {{ ...ProductTexts }} }}
{_PRODUCT_TEXTS}
"""
_READ_PRODUCTS = f"""
query ($after: String) {{
  translatableResources(resourceType: PRODUCT, first: 50, after: $after) {{
    nodes {{ ...ProductTexts }}
    pageInfo {{ hasNextPage endCursor }}
  }}
}}
{_PRODUCT_TEXTS}
"""
_DEMO_PRODUCTS = """
query ($after: String) {
  products(first: 50, after: $after, query: "tag:\\"translation-review-demo\\"") {
    nodes { id handle tags }
    pageInfo { hasNextPage endCursor }
  }
}
"""


def source_values(client: ShopifyClient) -> list[str]:
    source = client.query("__type", _SOURCE_VALUES)["__type"]
    return [value["name"] for value in source["enumValues"]] if source else []


def shop_locales(client: ShopifyClient) -> dict[str, bool]:
    """The enabled locales, each with whether it is the store's main language."""
    locales = client.query("shopLocales", _LOCALES)["shopLocales"]
    return {locale["locale"]: locale["primary"] for locale in locales}


def locale_visibility(client: ShopifyClient) -> dict[str, bool]:
    """The enabled locales, each with whether customers can see it."""
    locales = client.query("shopLocales", _LOCALE_VISIBILITY)["shopLocales"]
    return {locale["locale"]: locale["published"] for locale in locales}


def online_pages(client: ShopifyClient) -> dict[str, str]:
    """The address of each product that is published in the online store, by product id."""
    pages = {}
    for product in client.pages("products", _ONLINE_PAGES):
        address = product["onlineStoreUrl"]
        # A store behind a password page gives only the preview address, even of published products.
        if not address and _is_published(product):
            address = product["onlineStorePreviewUrl"]
        if address:
            pages[product["id"]] = address
    return pages


def _is_published(product: dict[str, Any]) -> bool:
    published_at = product["publishedAt"]
    return (
        product["status"] == "ACTIVE"
        and published_at is not None
        and datetime.fromisoformat(published_at) <= datetime.now(UTC)
    )


def create_product(client: ShopifyClient, product: dict[str, Any]) -> str:
    """Create a draft with the demo tag, so that customers never see it and it can be found."""
    draft = product | {"status": "DRAFT", "tags": [DEMO_TAG]}
    payload = client.mutate("productCreate", _CREATE_PRODUCT, {"product": draft})
    product_id: str = payload["product"]["id"]
    return product_id


def update_product(client: ShopifyClient, product: dict[str, Any]) -> None:
    client.mutate("productUpdate", _UPDATE_PRODUCT, {"product": product})


def delete_product(client: ShopifyClient, product_id: str) -> None:
    client.mutate("productDelete", _DELETE_PRODUCT, {"input": {"id": product_id}})


def register_translations(
    client: ShopifyClient, product_id: str, translations: list[dict[str, str]]
) -> None:
    client.mutate(
        "translationsRegister", _REGISTER, {"id": product_id, "translations": translations}
    )


def remove_translation(client: ShopifyClient, product_id: str, key: str, locale: str) -> None:
    client.mutate(
        "translationsRemove", _REMOVE, {"id": product_id, "keys": [key], "locales": [locale]}
    )


def read_product(client: ShopifyClient, product_id: str) -> dict[str, Any] | None:
    """The product's texts and translations, or None when the store does not have it."""
    product: dict[str, Any] | None = client.query(
        "translatableResource", _READ_PRODUCT, {"id": product_id}
    )["translatableResource"]
    return product


def read_products(client: ShopifyClient) -> Iterator[dict[str, Any]]:
    return client.pages("translatableResources", _READ_PRODUCTS)


def demo_products(client: ShopifyClient) -> dict[str, str]:
    """The ids of the products with the demo tag, by handle."""
    # The search also finds similar tags, and these products may be deleted.
    return {
        product["handle"]: product["id"]
        for product in client.pages("products", _DEMO_PRODUCTS)
        if DEMO_TAG in product["tags"]
    }
