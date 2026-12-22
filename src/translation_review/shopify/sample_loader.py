from collections.abc import Callable, Sequence

from translation_review.catalogue import Field, ProductText, Translation
from translation_review.sample_data import load_catalogue
from translation_review.shopify.client import ShopifyClient
from translation_review.shopify.languages import require_languages
from translation_review.shopify.operations import (
    create_product,
    delete_product,
    demo_products,
    read_product,
    register_translations,
    update_product,
)
from translation_review.stores import StoreError

_PRODUCT_FIELDS = {Field.TITLE: "title", Field.DESCRIPTION: "descriptionHtml"}


def load_sample(client: ShopifyClient, write: bool, report: Callable[[str], None]) -> None:
    """Create or update the sample products. Without writing, only say what would be done."""
    require_languages(client, every=True)
    sample = load_catalogue(apply_updates=False)
    existing = demo_products(client)
    ids: dict[str, str] = {}
    for handle in dict.fromkeys(text.product_id for text in sample.texts):
        texts = [text for text in sample.texts if text.product_id == handle]
        translations = [t for t in sample.translations if t.text.product_id == handle]
        action = "update" if handle in existing else "create"
        if write:
            ids[handle] = _load_product(client, existing.get(handle), texts, translations, report)
            report(f"{action.capitalize()}d {handle} with {len(translations)} translations")
        else:
            report(f"Would {action} {handle} with {len(translations)} translations")
    # Only a change made after the translations marks them as outdated.
    for text in load_catalogue().texts:
        if text not in sample.texts:
            if write:
                field = _PRODUCT_FIELDS[text.field]
                update_product(client, {"id": ids[text.product_id], field: text.value})
                report(f"Changed the original of {text.product_id} after its translation")
            else:
                report(f"Would then change the original of {text.product_id}")


def reset_sample(client: ShopifyClient, write: bool, report: Callable[[str], None]) -> None:
    products = demo_products(client)
    if not products:
        report("The store has no sample products")
    for handle, product_id in products.items():
        if write:
            delete_product(client, product_id)
        report(f"{'Deleted' if write else 'Would delete'} {handle}")


def _load_product(
    client: ShopifyClient,
    product_id: str | None,
    texts: Sequence[ProductText],
    translations: Sequence[Translation],
    report: Callable[[str], None],
) -> str:
    handle = texts[0].product_id
    values = {_PRODUCT_FIELDS[text.field]: text.value for text in texts}
    if product_id is None:
        product_id = create_product(client, values | {"handle": handle})
    else:
        update_product(client, values | {"id": product_id})
    stored = read_product(client, product_id)
    if stored is None:
        raise StoreError(f"{handle}: the store does not return the product just saved")
    content = {entry["key"]: entry for entry in stored["translatableContent"]}
    for text in texts:
        if content[text.field.value]["value"] != text.value:
            report(f"Note: the store's {text.field.name.lower()} of {handle} differs from ours")
    register_translations(
        client,
        product_id,
        [
            {
                "key": translation.text.field.value,
                "locale": translation.locale,
                "value": translation.value,
                "source": translation.source,
                "translatableContentDigest": content[translation.text.field.value]["digest"],
            }
            for translation in translations
        ],
    )
    return product_id
