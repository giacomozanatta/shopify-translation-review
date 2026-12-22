import re
import time
from collections.abc import Callable, Iterator, Mapping
from typing import Any

import httpx

from translation_review.config import StoreSettings

SHOPIFY_API_VERSION = "2027-01"

_APPROVED_SCOPES = frozenset(
    {
        "write_products",
        "write_translations",
        "read_locales",
        # Included in the two write scopes, and listed by some stores.
        "read_products",
        "read_translations",
    }
)
_TOKEN_PROBLEMS = {
    "app_not_installed": "the app is not installed on the store. Install it from the Dev Dashboard",
    "shop_not_permitted": "the app and the store must belong to the same organization",
    "application_cannot_be_found": "no app has this SHOPIFY_CLIENT_ID",
}
_RETRIES = 5
_TIMEOUT_SECONDS = 30
# A token is replaced a little early, so that it cannot expire on the way to the store.
_EXPIRY_MARGIN_SECONDS = 60


class StoreError(Exception):
    """What the store answered. Never holds a request, because requests carry the token."""


class UnapprovedScopes(Exception):
    pass


class ShopifyClient:
    def __init__(
        self,
        settings: StoreSettings,
        *,
        allow_writes: bool = False,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        now: Callable[[], float] = time.monotonic,
    ) -> None:
        self._settings = settings
        self._allow_writes = allow_writes
        self._http = httpx.Client(
            base_url=f"https://{settings.store}/admin",
            transport=transport,
            timeout=_TIMEOUT_SECONDS,
        )
        self._sleep = sleep
        self._now = now
        self._token = ""
        self._token_expires_at = 0.0
        self._scopes: tuple[str, ...] = ()

    def scopes(self) -> tuple[str, ...]:
        """What the store lets the app do, once checked to be no more than it needs."""
        self._current_token()
        return self._scopes

    def query(
        self, operation: str, document: str, variables: Mapping[str, Any] | None = None
    ) -> dict[str, Any]:
        for _ in range(_RETRIES):
            answer = self._send(operation, document, variables)
            if "THROTTLED" not in _codes(answer):
                return _data(operation, answer)
            self._sleep(_seconds_to_wait(answer))
        return _data(operation, self._send(operation, document, variables))

    def mutate(self, operation: str, document: str, variables: Mapping[str, Any]) -> dict[str, Any]:
        """Change the store. Never repeated, because a failed change may still have been made."""
        if not self._allow_writes:
            raise StoreError(f"{operation}: refused, this connection is read-only")
        try:
            answer = self._send(operation, document, variables)
        except _ConnectionLost as error:
            raise StoreError(f"{error}. The change may or may not have been made") from None
        payload: dict[str, Any] = _data(operation, answer).get(operation) or {}
        problems = payload.get("userErrors", [])
        if problems:
            raise StoreError(f"{operation}: {'; '.join(map(_user_error, problems))}")
        return payload

    def pages(self, operation: str, document: str) -> Iterator[Any]:
        """Every node of a paged query, which takes the cursor in $after."""
        cursor = None
        while True:
            connection = self.query(operation, document, {"after": cursor})[operation]
            yield from connection["nodes"]
            if not connection["pageInfo"]["hasNextPage"]:
                return
            cursor = connection["pageInfo"]["endCursor"]

    def _send(
        self, operation: str, document: str, variables: Mapping[str, Any] | None
    ) -> dict[str, Any]:
        token = self._current_token()
        response = self._post(
            operation,
            f"/api/{SHOPIFY_API_VERSION}/graphql.json",
            json={"query": document, "variables": variables or {}},
            headers={"X-Shopify-Access-Token": token},
        )
        if response.status_code != httpx.codes.OK:
            raise StoreError(f"{operation}: the store answered HTTP {response.status_code}")
        return _json_object(operation, response)

    def _current_token(self) -> str:
        if self._now() >= self._token_expires_at:
            self._request_token()
        return self._token

    def _request_token(self) -> None:
        operation = "access token"
        response = self._post(
            operation,
            "/oauth/access_token",
            data={
                "client_id": self._settings.client_id,
                "client_secret": self._settings.client_secret,
                "grant_type": "client_credentials",
            },
        )
        if response.status_code != httpx.codes.OK:
            raise StoreError(f"{operation}: {_token_problem(response)}")
        match _json_object(operation, response):
            case {
                "access_token": str(token),
                "scope": str(scope),
                "expires_in": int(lifetime),
            }:
                scopes = tuple(name.strip() for name in scope.split(",") if name.strip())
            case _:
                raise StoreError(f"{operation}: the store's answer has no token or no scopes")
        unapproved = sorted(set(scopes) - _APPROVED_SCOPES)
        if unapproved:
            raise UnapprovedScopes(
                f"The store gives the app more access than it needs: {', '.join(unapproved)}. "
                "Remove these scopes from the app, then release and install it again"
            )
        self._token, self._scopes = token, scopes
        self._token_expires_at = self._now() + lifetime - _EXPIRY_MARGIN_SECONDS

    def _post(self, operation: str, path: str, **content: Any) -> httpx.Response:  # noqa: ANN401
        try:
            return self._http.post(path, **content)
        except httpx.TransportError as error:
            # The original error holds the request, and with it the token or the secret.
            problem = type(error).__name__
        raise _ConnectionLost(f"{operation}: no answer from the store ({problem})")


class _ConnectionLost(StoreError):
    pass


def _token_problem(response: httpx.Response) -> str:
    # The answer may repeat what was sent, so only known codes are looked for.
    for code, advice in _TOKEN_PROBLEMS.items():
        if re.search(rf"\b{code}\b", response.text):
            return advice
    return (
        f"the store answered HTTP {response.status_code}. "
        "Check SHOPIFY_CLIENT_ID and SHOPIFY_CLIENT_SECRET"
    )


def _json_object(operation: str, response: httpx.Response) -> dict[str, Any]:
    try:
        content = response.json()
    except ValueError:
        content = None
    if not isinstance(content, dict):
        raise StoreError(f"{operation}: the store's answer is not a JSON object")
    return content


def _data(operation: str, answer: dict[str, Any]) -> dict[str, Any]:
    errors = _errors(answer)
    if errors:
        raise StoreError(f"{operation}: {'; '.join(map(_error, errors))}")
    data = answer.get("data")
    if not isinstance(data, dict):
        raise StoreError(f"{operation}: the store's answer has no data")
    return data


def _codes(answer: dict[str, Any]) -> list[str | None]:
    return [error.get("extensions", {}).get("code") for error in _errors(answer)]


def _errors(answer: dict[str, Any]) -> list[dict[str, Any]]:
    errors = answer.get("errors") or []
    # Some answers hold a single text instead of a list.
    return [{"message": errors}] if isinstance(errors, str) else errors


def _error(error: dict[str, Any]) -> str:
    return _with_code(error["message"], error.get("extensions", {}).get("code"))


def _user_error(error: dict[str, Any]) -> str:
    message = _with_code(error["message"], error.get("code"))
    return f"{'.'.join(error['field'])}: {message}" if error.get("field") else message


def _with_code(message: str, code: str | None) -> str:
    return f"{message} ({code})" if code else message


def _seconds_to_wait(answer: dict[str, Any]) -> float:
    match answer.get("extensions"):
        case {
            "cost": {
                "requestedQueryCost": int(needed) | float(needed),
                "throttleStatus": {
                    "currentlyAvailable": int(available) | float(available),
                    "restoreRate": int(rate) | float(rate),
                },
            }
        } if rate > 0:
            return max(1.0, (needed - available) / rate)
        case _:
            return 1.0
