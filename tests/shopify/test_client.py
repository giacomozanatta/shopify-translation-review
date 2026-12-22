from urllib.parse import parse_qs

import httpx
import pytest
from fake_store import TOKEN, FakeStore, cost, throttled

from translation_review.shopify.client import ShopifyClient
from translation_review.stores import StoreError

QUERY = "query { shop { name } }"
MUTATION = "mutation { productDelete { userErrors { message } } }"


def answer(data: object) -> httpx.Response:
    return httpx.Response(200, json={"data": data})


def test_token_is_requested_with_the_app_credentials_and_reused() -> None:
    store = FakeStore()
    store.answers = [answer({"shop": 1}), answer({"shop": 2})]
    client = store.client()

    client.query("shop", QUERY)
    client.query("shop", QUERY)

    [request] = store.token_requests
    assert str(request.url) == "https://example-store.myshopify.com/admin/oauth/access_token"
    assert parse_qs(request.content.decode()) == {
        "client_id": ["fake-client-id"],
        "client_secret": ["fake-secret-do-not-show"],
        "grant_type": ["client_credentials"],
    }


def test_expired_token_is_requested_again() -> None:
    store = FakeStore()
    store.answers = [answer({}), answer({}), answer({})]
    clock = [0.0]
    client = store.client(now=lambda: clock[0])

    client.query("shop", QUERY)
    clock[0] = 80_000
    client.query("shop", QUERY)
    assert len(store.token_requests) == 1

    clock[0] = 86_399
    client.query("shop", QUERY)
    assert len(store.token_requests) == 2


def test_request_goes_to_the_pinned_api_version_with_the_token() -> None:
    store = FakeStore()
    store.answers = [answer({"shop": {"name": "Example"}})]

    assert store.client().query("shop", QUERY) == {"shop": {"name": "Example"}}

    [request] = store.requests
    assert request.method == "POST"
    assert str(request.url) == (
        "https://example-store.myshopify.com/admin/api/2027-01/graphql.json"
    )
    assert request.headers["X-Shopify-Access-Token"] == TOKEN


@pytest.mark.parametrize(("available", "expected"), [(0, 5.0), (450, 1.0)])
def test_throttled_query_waits_until_the_store_can_answer(available: int, expected: float) -> None:
    store = FakeStore()
    store.answers = [throttled(available), answer({"shop": 1})]
    waits: list[float] = []

    assert store.client(sleep=waits.append).query("shop", QUERY) == {"shop": 1}
    assert waits == [expected]


def test_throttled_query_is_retried_five_times_then_fails() -> None:
    store = FakeStore()
    store.answers = [throttled() for _ in range(10)]

    with pytest.raises(StoreError, match="THROTTLED"):
        store.client().query("shop", QUERY)

    assert len(store.requests) == 6


def test_throttled_change_is_never_repeated() -> None:
    store = FakeStore()
    store.answers = [throttled(), throttled()]

    with pytest.raises(StoreError, match="THROTTLED"):
        store.client(allow_writes=True).mutate("productDelete", MUTATION, {})

    assert len(store.requests) == 1


def test_change_is_refused_before_any_request_unless_writing_is_allowed() -> None:
    store = FakeStore()

    with pytest.raises(StoreError, match="read-only"):
        store.client().mutate("productDelete", MUTATION, {})

    assert store.requests == store.token_requests == []


def test_error_names_the_operation_code_and_message() -> None:
    store = FakeStore()
    error = {"message": "Access denied", "extensions": {"code": "ACCESS_DENIED"}}
    store.answers = [httpx.Response(200, json={"errors": [error], "extensions": cost(1)})]

    with pytest.raises(StoreError, match=r"^shop: Access denied \(ACCESS_DENIED\)$"):
        store.client().query("shop", QUERY)


def test_refused_change_names_the_field_code_and_message() -> None:
    store = FakeStore()
    errors = [
        {"field": ["translations", "0"], "message": "Invalid", "code": "INVALID"},
        {"field": None, "message": "Also wrong"},
    ]
    store.answers = [answer({"productDelete": {"userErrors": errors}})]

    with pytest.raises(StoreError) as raised:
        store.client(allow_writes=True).mutate("productDelete", MUTATION, {})

    assert str(raised.value) == ("productDelete: translations.0: Invalid (INVALID); Also wrong")


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500, text="oops"),
        httpx.Response(302, headers={"Location": "https://example.com/"}),
        httpx.Response(200, text="<html>not JSON</html>"),
        httpx.Response(200, json=["unexpected"]),
        httpx.Response(200, json={"data": None}),
        httpx.Response(200, json={"errors": "Not Found"}),
    ],
)
def test_unusable_answer_is_an_error(response: httpx.Response) -> None:
    store = FakeStore()
    store.answers = [response]

    with pytest.raises(StoreError, match=r"^shop: "):
        store.client().query("shop", QUERY)


def test_lost_connection_during_a_change_says_it_may_have_happened() -> None:
    store = FakeStore()
    store.answers = [httpx.ReadTimeout("slow")]

    with pytest.raises(StoreError, match="may or may not have been made"):
        store.client(allow_writes=True).mutate("productDelete", MUTATION, {})


@pytest.mark.parametrize(
    ("code", "advice"),
    [
        ("app_not_installed", "not installed"),
        ("shop_not_permitted", "same organization"),
        ("application_cannot_be_found", "SHOPIFY_CLIENT_ID"),
    ],
)
def test_refused_credentials_explain_what_to_fix(code: str, advice: str) -> None:
    store = FakeStore()
    store.token_response = httpx.Response(400, text=f"Oauth error {code}: details")

    with pytest.raises(StoreError, match=advice):
        store.client().query("shop", QUERY)


def test_pages_are_read_until_the_last() -> None:
    def page(nodes: list[int], cursor: str | None) -> httpx.Response:
        info = {"hasNextPage": cursor is not None, "endCursor": cursor}
        return answer({"products": {"nodes": nodes, "pageInfo": info}})

    store = FakeStore()
    store.answers = [page([1, 2], "second"), page([3], None)]
    client: ShopifyClient = store.client()

    assert list(client.pages("products", "query { products }")) == [1, 2, 3]
    assert b'"after":null' in store.requests[0].content.replace(b" ", b"")
    assert b'"after":"second"' in store.requests[1].content.replace(b" ", b"")
