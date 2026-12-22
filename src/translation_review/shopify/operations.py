"""GraphQL documents, named after the operation they call."""

from typing import Any

from translation_review.shopify.client import ShopifyClient

DEMO_TAG = "translation-review-demo"

_SOURCE_VALUES = """
query { __type(name: "TranslationSource") { enumValues { name } } }
"""
_LOCALES = """
query { shopLocales { locale } }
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
_READ_TRANSLATIONS = """
query ($id: ID!, $locale: String!) {
  translatableResource(resourceId: $id) {
    translatableContent { key value digest }
    translations(locale: $locale) { key value source outdated }
  }
}
"""


def source_values(client: ShopifyClient) -> list[str]:
    source = client.query("__type", _SOURCE_VALUES)["__type"]
    return [value["name"] for value in source["enumValues"]] if source else []


def enabled_locales(client: ShopifyClient) -> list[str]:
    return [locale["locale"] for locale in client.query("shopLocales", _LOCALES)["shopLocales"]]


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


def read_translations(client: ShopifyClient, product_id: str, locale: str) -> dict[str, Any]:
    resource: dict[str, Any] = client.query(
        "translatableResource", _READ_TRANSLATIONS, {"id": product_id, "locale": locale}
    )["translatableResource"]
    return resource
