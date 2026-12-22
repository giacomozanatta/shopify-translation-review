import logging
import traceback
from collections.abc import Callable

import httpx
import pytest
from fake_store import SECRET, SETTINGS, TOKEN, FakeStore, throttled

from translation_review.shopify.client import StoreError


def refuse_token(store: FakeStore) -> None:
    store.token_response = httpx.Response(401, text=f"wrong secret {SECRET}")


def return_unusable_token(store: FakeStore) -> None:
    store.token_response = httpx.Response(200, json={"access_token": TOKEN})


def answer_with(*answers: httpx.Response | Exception) -> Callable[[FakeStore], None]:
    return lambda store: store.answers.extend(answers)


@pytest.mark.parametrize(
    "fail",
    [
        refuse_token,
        return_unusable_token,
        answer_with(httpx.Response(401, json={"errors": f"bad token {TOKEN}"})),
        answer_with(httpx.Response(200, json={"errors": [{"message": "Denied"}]})),
        answer_with(
            httpx.Response(200, json={"data": {"change": {"userErrors": [{"message": "Invalid"}]}}})
        ),
        answer_with(throttled()),
        answer_with(httpx.ConnectError("no network")),
    ],
)
def test_no_failure_shows_the_token_the_secret_or_a_header(
    fail: Callable[[FakeStore], None], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    store = FakeStore()
    fail(store)

    with pytest.raises(StoreError) as raised:
        store.client(allow_writes=True).mutate("change", "mutation { change }", {})

    shown = "".join(traceback.format_exception(raised.value)) + str(raised.value) + caplog.text
    for hidden in (TOKEN, SECRET, "X-Shopify-Access-Token"):
        assert hidden.lower() not in shown.lower()
    assert raised.value.__context__ is None or raised.value.__suppress_context__


def test_settings_and_client_do_not_show_the_secret_when_printed() -> None:
    client = FakeStore().client()
    client.scopes()

    assert SECRET not in repr(SETTINGS)
    assert SECRET not in repr(client)
    assert TOKEN not in repr(client)
