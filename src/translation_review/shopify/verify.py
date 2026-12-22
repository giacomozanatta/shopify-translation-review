import time
from collections.abc import Callable
from typing import Any

from translation_review.catalogue import Locale, Source
from translation_review.shopify.client import ShopifyClient, StoreError
from translation_review.shopify.operations import (
    DEMO_TAG,
    create_product,
    delete_product,
    enabled_locales,
    read_translations,
    register_translations,
    source_values,
    update_product,
)

# Recognisable in the store's admin, in case the product cannot be deleted.
_ORIGINAL_TITLE = "Wool scarf (temporary test product)"
_EDITED_TITLE = "Merino wool scarf (temporary test product)"
_ITALIAN_TITLE = "Sciarpa di lana (prodotto di prova temporaneo)"
_READS = 10


def verify_store(
    client: ShopifyClient,
    report: Callable[[str], None],
    sleep: Callable[[float], None] = time.sleep,
) -> bool:
    """Check on a temporary product that the store keeps what the review depends on."""
    report(f"Scopes: {', '.join(client.scopes())}")
    found, expected = sorted(source_values(client)), sorted(Source)
    if found != expected:
        report(f"FAIL: the store's translation sources are {', '.join(found)}")
        report(f"      This tool expects {', '.join(expected)}")
        return False
    report(f"PASS: the translation sources are {', '.join(expected)}")
    if Locale.IT not in enabled_locales(client):
        report("FAIL: Italian is not enabled. Add it in the store's Settings, under Languages")
        return False

    product_id = create_product(client, {"title": _ORIGINAL_TITLE})
    try:
        results = [
            _check_source(client, product_id, Source.AUTO_TRANSLATED, report),
            _check_source(client, product_id, Source.MANUAL, report),
            _check_outdated(client, product_id, report, sleep),
        ]
    finally:
        deleted = _delete(client, product_id, report)
    return all(results) and deleted


def _check_source(
    client: ShopifyClient, product_id: str, source: Source, report: Callable[[str], None]
) -> bool:
    resource = read_translations(client, product_id, Locale.IT)
    [title] = [text for text in resource["translatableContent"] if text["key"] == "title"]
    translation = {
        "key": "title",
        "locale": Locale.IT,
        "value": _ITALIAN_TITLE,
        "source": source,
        "translatableContentDigest": title["digest"],
    }
    register_translations(client, product_id, [translation])
    found = _translated_title(client, product_id).get("source")
    passed = found == source
    report(f"{'PASS' if passed else 'FAIL'}: a translation saved as {source} reads back as {found}")
    return passed


def _check_outdated(
    client: ShopifyClient,
    product_id: str,
    report: Callable[[str], None],
    sleep: Callable[[float], None],
) -> bool:
    update_product(client, {"id": product_id, "title": _EDITED_TITLE})
    # The store does not say how soon it marks a translation.
    for _ in range(_READS):
        translation = _translated_title(client, product_id)
        if translation.get("outdated"):
            report("PASS: changing the original marks its translation as outdated")
            report(f"Note: the source of the outdated translation is {translation['source']}")
            return True
        sleep(1)
    report(f"FAIL: the translation is not outdated {_READS} seconds after the original changed")
    return False


def _translated_title(client: ShopifyClient, product_id: str) -> dict[str, Any]:
    translations = read_translations(client, product_id, Locale.IT)["translations"]
    return next((entry for entry in translations if entry["key"] == "title"), {})


def _delete(client: ShopifyClient, product_id: str, report: Callable[[str], None]) -> bool:
    try:
        delete_product(client, product_id)
    except StoreError as error:
        report(f"FAIL: {error}")
        report(f'      Delete it by hand: the draft tagged "{DEMO_TAG}", {product_id}')
        return False
    report("The temporary product was deleted")
    return True
