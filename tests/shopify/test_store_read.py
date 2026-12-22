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


def reads(fake: FakeStore) -> int:
    """How many times product texts were read."""
    return sum("translatableResource" in document for document in fake.documents)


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
    assert reads(fake) == 1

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
    assert reads(fake) == 2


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
    assert reads(fake) == 2
    assert fake.mutations == []


def test_failed_sync_keeps_what_was_read_before() -> None:
    fake = with_products("Coat")
    store = ShopifyStore(fake.client(), ())
    store.catalogue()
    fake.answers = [httpx.Response(403)]

    with pytest.raises(StoreError):
        store.sync()

    assert titles(store) == ["Coat"]


def published(fake: FakeStore, url: str | None) -> dict[tuple[str, Locale], str]:
    fake.products["gid://shopify/Product/1"]["onlineStoreUrl"] = url
    return dict(ShopifyStore(fake.client(), ()).catalogue().product_pages)


def test_published_product_has_a_page_in_each_published_language() -> None:
    fake = with_products("Coat", "Boots")

    assert published(fake, "https://example.com/products/coat") == {
        ("gid://shopify/Product/1", Locale.IT): "https://example.com/it/products/coat",
        ("gid://shopify/Product/1", Locale.NL): "https://example.com/nl/products/coat",
    }


PREVIEW = "https://example.com/products/coat?key=1"


@pytest.mark.parametrize(
    ("status", "published_at", "is_shown"),
    [
        ("ACTIVE", "2026-01-01T00:00:00Z", True),
        ("ACTIVE", "2999-01-01T00:00:00Z", False),
        ("ACTIVE", None, False),
        ("DRAFT", "2026-01-01T00:00:00Z", False),
    ],
)
def test_store_behind_a_password_gives_the_page_of_published_products_as_a_preview(
    status: str, published_at: str | None, is_shown: bool
) -> None:
    fake = with_products("Coat")
    fake.products["gid://shopify/Product/1"] |= {
        "status": status,
        "publishedAt": published_at,
        "onlineStorePreviewUrl": PREVIEW,
    }

    pages = published(fake, None)

    assert pages.get(("gid://shopify/Product/1", Locale.IT)) == (
        "https://example.com/it/products/coat" if is_shown else None
    )


def test_languages_are_those_enabled_in_the_store_even_if_customers_cannot_see_them() -> None:
    fake = with_products("Coat")
    fake.locales = ["en", "nl", "fr"]
    fake.unpublished = {"nl"}

    assert ShopifyStore(fake.client(), ()).catalogue().languages == (Locale.NL,)


def test_language_that_customers_cannot_see_has_no_pages() -> None:
    fake = with_products("Coat")
    fake.unpublished = {"nl"}

    assert published(fake, "https://example.com/products/coat") == {
        ("gid://shopify/Product/1", Locale.IT): "https://example.com/it/products/coat"
    }


@pytest.mark.parametrize(
    "url", [None, "javascript:alert(1)", "http://example.com/products/coat", "https://example.com/"]
)
def test_unpublished_product_or_unexpected_address_has_no_page(url: str | None) -> None:
    assert published(with_products("Coat"), url) == {}
