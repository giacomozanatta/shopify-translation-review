import httpx
import pytest
from fake_store import FakeStore

from translation_review.shopify.client import UnapprovedScopes
from translation_review.stores import StoreError


@pytest.mark.parametrize(
    "scopes",
    [
        "write_products,write_translations,read_locales",
        "read_products, write_products, read_translations, write_translations, read_locales",
        "read_locales",
    ],
)
def test_approved_scopes_are_accepted(scopes: str) -> None:
    store = FakeStore()
    store.scopes = scopes

    assert "read_locales" in store.client().scopes()


def test_any_other_scope_stops_before_the_first_request_and_is_named() -> None:
    store = FakeStore()
    store.scopes += ",read_customers,write_orders"

    with pytest.raises(UnapprovedScopes, match="read_customers, write_orders"):
        store.client().query("shop", "query { shop }")

    assert store.requests == []


def test_unlisted_scopes_are_not_assumed_to_be_fine() -> None:
    store = FakeStore()
    store.token_response = httpx.Response(200, json={"access_token": "x", "expires_in": 86399})

    with pytest.raises(StoreError):
        store.client().scopes()
