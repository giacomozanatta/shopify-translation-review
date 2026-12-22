from pathlib import Path

import httpx
import pytest
from fake_store import FakeStore

from translation_review.catalogue import Field, Locale, Source
from translation_review.shopify.store import ShopifyStore
from translation_review.stores import StoreError

RESPONSES = Path(__file__).parent / "responses"
COAT, BOOTS = "gid://shopify/Product/11", "gid://shopify/Product/12"


def recorded(name: str) -> httpx.Response:
    return httpx.Response(200, content=(RESPONSES / f"{name}.json").read_bytes())


@pytest.fixture
def fake() -> FakeStore:
    fake = FakeStore()
    fake.answers = [recorded("translatable_resources_1"), recorded("translatable_resources_2")]
    return fake


def test_every_page_becomes_one_catalogue(fake: FakeStore) -> None:
    catalogue = ShopifyStore(fake.client(), ("Nordvik",)).catalogue()

    assert [
        (text.product_id, text.product_title, text.position, text.field, text.value, text.digest)
        for text in catalogue.texts
    ] == [
        (COAT, "Warm Coat", 0, Field.TITLE, "Warm Coat", "d1"),
        (COAT, "Warm Coat", 0, Field.DESCRIPTION, "<p>Weighs 2.2 lb</p>", "d2"),
        (BOOTS, "Boots", 1, Field.TITLE, "Boots", "d4"),
    ]
    assert catalogue.protected_names == ("Nordvik",)
    assert fake.mutations == []


def test_translations_keep_their_source_and_outdated_mark(fake: FakeStore) -> None:
    catalogue = ShopifyStore(fake.client(), ()).catalogue()

    assert [
        (t.text.product_title, t.text.field, t.locale, t.value, t.source, t.outdated)
        for t in catalogue.translations
    ] == [
        ("Warm Coat", Field.TITLE, Locale.IT, "Cappotto caldo", Source.AUTO_TRANSLATED, False),
        ("Warm Coat", Field.DESCRIPTION, Locale.IT, "<p>Pesa 2,2 kg</p>", Source.MANUAL, True),
        ("Warm Coat", Field.TITLE, Locale.NL, "Warme jas", Source.UNKNOWN, False),
        ("Boots", Field.TITLE, Locale.NL, "", Source.AUTO_TRANSLATED, False),
    ]


def test_unknown_source_is_an_error_and_not_guessed() -> None:
    fake = FakeStore()
    content = recorded("translatable_resources_2").text.replace("AUTO_TRANSLATED", "ROBOT")
    fake.answers = [httpx.Response(200, text=content)]

    with pytest.raises(StoreError, match="ROBOT"):
        ShopifyStore(fake.client(), ()).catalogue()


def with_products(*titles: str) -> FakeStore:
    fake = FakeStore()
    for title in titles:
        fake._create({"product": {"title": title}})
    return fake


def titles(store: ShopifyStore) -> list[str]:
    return [text.value for text in store.catalogue().texts]


def test_store_is_read_once_and_again_after_five_minutes() -> None:
    fake = with_products("Coat")
    clock = [0.0]
    store = ShopifyStore(fake.client(), (), now=lambda: clock[0])
    assert titles(store) == ["Coat"]
    fake.products["gid://shopify/Product/1"]["title"] = "New coat"

    clock[0] = 299
    assert titles(store) == ["Coat"]
    assert len(fake.requests) == 1

    clock[0] = 300
    assert titles(store) == ["New coat"]


def test_refresh_reads_only_that_product_and_keeps_the_order() -> None:
    fake = with_products("Coat", "Boots", "Scarf")
    store = ShopifyStore(fake.client(), ())
    store.catalogue()
    for product in fake.products.values():
        product["title"] += " 2"

    store.refresh("gid://shopify/Product/2")

    assert titles(store) == ["Coat", "Boots 2", "Scarf"]
    assert len(fake.requests) == 2


def test_refresh_drops_a_product_deleted_from_the_store() -> None:
    fake = with_products("Coat", "Boots")
    store = ShopifyStore(fake.client(), ())
    store.catalogue()
    del fake.products["gid://shopify/Product/1"]

    store.refresh("gid://shopify/Product/1")

    assert titles(store) == ["Boots"]


def test_sync_reads_the_whole_store_at_once_and_restarts_the_five_minutes() -> None:
    fake = with_products("Coat")
    clock = [0.0]
    store = ShopifyStore(fake.client(), (), now=lambda: clock[0])
    store.catalogue()
    fake.products["gid://shopify/Product/1"]["title"] = "New coat"
    fake._create({"product": {"title": "Boots"}})

    clock[0] = 200
    store.sync()

    assert titles(store) == ["New coat", "Boots"]
    clock[0] = 499
    store.catalogue()
    assert len(fake.requests) == 2
    assert fake.mutations == []


def test_failed_sync_keeps_what_was_read_before() -> None:
    fake = with_products("Coat")
    store = ShopifyStore(fake.client(), ())
    store.catalogue()
    fake.answers = [httpx.Response(403)]

    with pytest.raises(StoreError):
        store.sync()

    assert titles(store) == ["Coat"]
