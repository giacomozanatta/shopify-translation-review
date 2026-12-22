"""An in-memory store that answers like the pages of Shopify's API reference."""

import json
from collections.abc import Callable
from typing import Any
from urllib.parse import parse_qs

import httpx

from translation_review.config import StoreSettings
from translation_review.shopify.client import ShopifyClient

STORE = "example-store.myshopify.com"
SECRET = "fake-secret-do-not-show"  # noqa: S105
TOKEN = "fake-token-do-not-show"  # noqa: S105
SETTINGS = StoreSettings(STORE, "fake-client-id", SECRET)
SCOPES = "write_products,write_translations,read_locales"


def cost(available: float) -> dict[str, Any]:
    status = {"maximumAvailable": 2000, "currentlyAvailable": available, "restoreRate": 100}
    return {"cost": {"requestedQueryCost": 500, "throttleStatus": status}}


def throttled(available: float = 0) -> httpx.Response:
    error = {"message": "Throttled", "extensions": {"code": "THROTTLED"}}
    return httpx.Response(200, json={"errors": [error], "extensions": cost(available)})


class FakeStore(httpx.MockTransport):
    def __init__(self) -> None:
        super().__init__(self._answer)
        self.scopes = SCOPES
        self.source_values = ["AUTO_TRANSLATED", "MANUAL", "UNKNOWN"]
        self.locales = ["en", "it", "nl"]
        self.token_response: httpx.Response | None = None
        self.answers: list[httpx.Response | Exception] = []
        self.token_requests: list[httpx.Request] = []
        self.requests: list[httpx.Request] = []
        self.product: dict[str, Any] | None = None
        self.deleted: list[str] = []
        self.failing: set[str] = set()
        self.kept_source: str | None = None
        self.reads_until_outdated = 0

    def client(self, **options: Any) -> ShopifyClient:  # noqa: ANN401
        options.setdefault("sleep", lambda seconds: None)
        return ShopifyClient(SETTINGS, transport=self, **options)

    @property
    def documents(self) -> list[str]:
        return [json.loads(request.content)["query"] for request in self.requests]

    @property
    def mutations(self) -> list[str]:
        return [document for document in self.documents if "mutation" in document]

    def _answer(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/admin/oauth/access_token":
            self.token_requests.append(request)
            assert parse_qs(request.content.decode())["client_secret"] == [SECRET]
            token = {"access_token": TOKEN, "scope": self.scopes, "expires_in": 86399}
            return self.token_response or httpx.Response(200, json=token)
        self.requests.append(request)
        if self.answers:
            answer = self.answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer
        body = json.loads(request.content)
        for name, resolve in self._resolvers().items():
            if name in body["query"]:
                if name in self.failing:
                    error = {"field": ["id"], "message": "Refused by the store"}
                    return httpx.Response(200, json={"data": {name: {"userErrors": [error]}}})
                return httpx.Response(200, json={"data": {name: resolve(body["variables"])}})
        raise AssertionError(f"unexpected request: {body['query']}")

    def _resolvers(self) -> dict[str, Callable[[dict[str, Any]], Any]]:
        return {
            "__type": lambda _: {"enumValues": [{"name": name} for name in self.source_values]},
            "shopLocales": lambda _: [{"locale": locale} for locale in self.locales],
            "productCreate": self._create,
            "productUpdate": self._update,
            "productDelete": self._delete,
            "translationsRegister": self._register,
            "translatableResource": self._read,
        }

    def _create(self, variables: dict[str, Any]) -> dict[str, Any]:
        self.product = {"id": "gid://shopify/Product/1", "translation": None, "outdated": False}
        self.product |= variables["product"]
        return {"product": {"id": self.product["id"]}, "userErrors": []}

    def _update(self, variables: dict[str, Any]) -> dict[str, Any]:
        assert self.product is not None
        self.product |= variables["product"]
        self.product["outdated"] = True
        return {"product": {"id": self.product["id"]}, "userErrors": []}

    def _delete(self, variables: dict[str, Any]) -> dict[str, Any]:
        self.deleted.append(variables["input"]["id"])
        return {"deletedProductId": variables["input"]["id"], "userErrors": []}

    def _register(self, variables: dict[str, Any]) -> dict[str, Any]:
        assert self.product is not None
        [translation] = variables["translations"]
        assert translation.pop("translatableContentDigest") == f"digest of {self.product['title']}"
        source = self.kept_source or translation["source"]
        self.product |= {"translation": translation | {"source": source}, "outdated": False}
        return {"translations": [], "userErrors": []}

    def _read(self, variables: dict[str, Any]) -> dict[str, Any]:
        assert self.product is not None
        title = self.product["title"]
        outdated = self.product["outdated"]
        if outdated and self.reads_until_outdated:
            self.reads_until_outdated -= 1
            outdated = False
        translation = self.product["translation"]
        return {
            "resourceId": variables["id"],
            "translatableContent": [
                {"key": "handle", "value": "check", "digest": "other", "locale": "en"},
                {"key": "title", "value": title, "digest": f"digest of {title}", "locale": "en"},
            ],
            "translations": [translation | {"outdated": outdated}] if translation else [],
        }
