import json
from typing import Any

import pytest
from fake_store import FakeStore

from translation_review.catalogue import (
    Field,
    Locale,
    Source,
    Translation,
    TranslationKey,
)
from translation_review.log import Version
from translation_review.shopify.store import ShopifyStore
from translation_review.stores import StoreError

COAT = "gid://shopify/Product/1"
TITLE = TranslationKey(COAT, Field.TITLE, Locale.IT)
DUTCH_TITLE = TranslationKey(COAT, Field.TITLE, Locale.NL)


@pytest.fixture
def fake() -> FakeStore:
    fake = FakeStore()
    fake._create({"product": {"title": "Coat"}})
    fake.products[COAT]["translations"] = {
        (locale, "title"): {
            "key": "title",
            "value": value,
            "source": "AUTO_TRANSLATED",
            "digest": "digest of Coat",
        }
        for locale, value in (("it", "Cappotto"), ("nl", "Jas"))
    }
    return fake


@pytest.fixture
def store(fake: FakeStore) -> ShopifyStore:
    store = ShopifyStore(fake.client(allow_writes=True), ())
    store.catalogue()
    return store


def variables(fake: FakeStore) -> dict[str, Any]:
    sent: dict[str, Any] = json.loads(fake.requests[-1].content)["variables"]
    return sent


def translations(store: ShopifyStore) -> dict[TranslationKey, Translation]:
    return {translation.key: translation for translation in store.catalogue().translations}


def test_register_sends_the_text_its_source_and_the_digest_last_read(
    fake: FakeStore, store: ShopifyStore
) -> None:
    fake.products[COAT]["title"] = "Warm coat"
    store.refresh(COAT)
    assert translations(store)[TITLE].outdated

    store.register(TITLE, Version("Cappotto caldo", Source.MANUAL))

    assert variables(fake) == {
        "id": COAT,
        "translations": [
            {
                "key": "title",
                "locale": "it",
                "value": "Cappotto caldo",
                "source": "MANUAL",
                "translatableContentDigest": "digest of Warm coat",
            }
        ],
    }


def test_remove_deletes_only_that_translation(fake: FakeStore, store: ShopifyStore) -> None:
    store.remove(TITLE)

    assert variables(fake) == {"id": COAT, "keys": ["title"], "locales": ["it"]}
    assert set(fake.products[COAT]["translations"]) == {("nl", "title")}


def test_write_is_shown_without_reading_again_as_the_store_now_has_it(
    fake: FakeStore, store: ShopifyStore
) -> None:
    fake.products[COAT]["title"] = "Warm coat"
    store.refresh(COAT)

    for key, version in (
        (TITLE, Version("Cappotto caldo", Source.MANUAL)),
        (DUTCH_TITLE, None),
        (DUTCH_TITLE, Version("Warme jas", Source.AUTO_TRANSLATED)),
    ):
        requests = len(fake.requests)
        if version is None:
            store.remove(key)
        else:
            store.register(key, version)
        shown = translations(store)
        assert len(fake.requests) == requests + 1
        store.sync()
        assert translations(store) == shown


@pytest.mark.parametrize("operation", ["translationsRegister", "translationsRemove"])
def test_refused_write_is_an_error_and_changes_nothing(
    fake: FakeStore, store: ShopifyStore, operation: str
) -> None:
    before = translations(store)
    fake.failing = {operation}

    with pytest.raises(StoreError, match=f"{operation}.*Refused by the store"):
        if operation == "translationsRegister":
            store.register(TITLE, Version("Cappotto caldo", Source.MANUAL))
        else:
            store.remove(TITLE)

    assert translations(store) == before


def test_connection_for_reading_refuses_to_write(fake: FakeStore) -> None:
    store = ShopifyStore(fake.client(), ())
    store.catalogue()

    with pytest.raises(StoreError, match="read-only"):
        store.remove(TITLE)

    assert fake.mutations == []
