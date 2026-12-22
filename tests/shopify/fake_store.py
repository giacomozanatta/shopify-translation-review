"""An in-memory store that answers like the pages of Shopify's API reference."""

import json
import re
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


_PUBLICATION = ("publishedAt", "onlineStoreUrl", "onlineStorePreviewUrl")


class FakeStore(httpx.MockTransport):
    def __init__(self) -> None:
        super().__init__(self._answer)
        self.scopes = SCOPES
        self.source_values = ["AUTO_TRANSLATED", "MANUAL", "UNKNOWN"]
        self.locales = ["en", "it", "nl"]
        self.unpublished: set[str] = set()
        self.stored_as: Callable[[str], str] = lambda description: description
        self.token_response: httpx.Response | None = None
        self.answers: list[httpx.Response | Exception] = []
        self.token_requests: list[httpx.Request] = []
        self.requests: list[httpx.Request] = []
        self.products: dict[str, dict[str, Any]] = {}
        self.created: list[dict[str, Any]] = []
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
            if re.search(rf"\b{name}\b", body["query"]):
                if name in self.failing:
                    error = {"field": ["id"], "message": "Refused by the store"}
                    return httpx.Response(200, json={"data": {name: {"userErrors": [error]}}})
                return httpx.Response(200, json={"data": {name: resolve(body["variables"])}})
        raise AssertionError(f"unexpected request: {body['query']}")

    def _resolvers(self) -> dict[str, Callable[[dict[str, Any]], Any]]:
        return {
            "__type": lambda _: {"enumValues": [{"name": name} for name in self.source_values]},
            "shopLocales": lambda _: [
                {
                    "locale": locale,
                    "primary": number == 0,
                    "published": locale not in self.unpublished,
                }
                for number, locale in enumerate(self.locales)
            ],
            "productCreate": self._create,
            "productUpdate": self._update,
            "productDelete": self._delete,
            "translationsRegister": self._register,
            "translationsRemove": self._remove,
            "translatableResources": self._read_all,
            "translatableResource": self._read,
            "products": self._find,
        }

    def _create(self, variables: dict[str, Any]) -> dict[str, Any]:
        product_id = f"gid://shopify/Product/{len(self.created) + 1}"
        product = {"handle": "from-title", "descriptionHtml": "", "translations": {}}
        self.products[product_id] = product | variables["product"] | {"id": product_id}
        self.created.append(self.products[product_id])
        return {"product": {"id": product_id}, "userErrors": []}

    def _update(self, variables: dict[str, Any]) -> dict[str, Any]:
        self.products[variables["product"]["id"]] |= variables["product"]
        return {"product": {"id": variables["product"]["id"]}, "userErrors": []}

    def _delete(self, variables: dict[str, Any]) -> dict[str, Any]:
        del self.products[variables["input"]["id"]]
        self.deleted.append(variables["input"]["id"])
        return {"deletedProductId": variables["input"]["id"], "userErrors": []}

    def _register(self, variables: dict[str, Any]) -> dict[str, Any]:
        product = self.products[variables["id"]]
        for translation in variables["translations"]:
            digest = translation["translatableContentDigest"]
            assert digest == f"digest of {self._texts(product)[translation['key']]}"
            product["translations"][translation["locale"], translation["key"]] = {
                "key": translation["key"],
                "value": translation["value"],
                "source": self.kept_source or translation["source"],
                "digest": digest,
            }
        return {"userErrors": []}

    def _remove(self, variables: dict[str, Any]) -> dict[str, Any]:
        translations = self.products[variables["id"]]["translations"]
        for locale in variables["locales"]:
            for key in variables["keys"]:
                translations.pop((locale, key), None)
        return {"userErrors": []}

    def _find(self, variables: dict[str, Any]) -> dict[str, Any]:
        found = [
            {key: product.get(key) for key in ("id", "handle", "tags", "status", *_PUBLICATION)}
            for product in self.products.values()
        ]
        return self._page(found, variables)

    def _read_all(self, variables: dict[str, Any]) -> dict[str, Any]:
        return self._page([self._resource(p) for p in self.products.values()], variables)

    def _read(self, variables: dict[str, Any]) -> dict[str, Any] | None:
        product = self.products.get(variables["id"])
        return None if product is None else self._resource(product)

    def _page(self, nodes: list[Any], variables: dict[str, Any]) -> dict[str, Any]:
        """Pages of four, so that the sample data needs several."""
        start = int(variables["after"] or 0)
        info = {"hasNextPage": start + 4 < len(nodes), "endCursor": str(start + 4)}
        return {"nodes": nodes[start : start + 4], "pageInfo": info}

    def _texts(self, product: dict[str, Any]) -> dict[str, str]:
        description = self.stored_as(product["descriptionHtml"])
        return {"handle": product["handle"], "title": product["title"], "body_html": description}

    def _resource(self, product: dict[str, Any]) -> dict[str, Any]:
        texts = self._texts(product)
        content = [
            {"key": key, "value": value, "digest": f"digest of {value}"}
            for key, value in texts.items()
        ]
        resource: dict[str, Any] = {
            "resourceId": product["id"],
            "translatableContent": content,
            "it": [],
            "nl": [],
        }
        for (locale, key), translation in product["translations"].items():
            outdated = translation["digest"] != f"digest of {texts[key]}"
            if outdated and self.reads_until_outdated:
                self.reads_until_outdated -= 1
                outdated = False
            shown = {name: translation[name] for name in ("key", "value", "source")}
            resource[locale].append(shown | {"outdated": outdated})
        return resource
