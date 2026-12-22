import re
from collections.abc import Mapping
from dataclasses import dataclass, field

_STORE_ADDRESS = re.compile(r"[a-z0-9][a-z0-9-]*\.myshopify\.com")


class InvalidSettings(Exception):
    pass


class WriteRefused(Exception):
    pass


@dataclass(frozen=True)
class StoreSettings:
    store: str
    client_id: str
    client_secret: str = field(repr=False)


def read_store_settings(environment: Mapping[str, str]) -> StoreSettings:
    values = []
    for name in ("SHOPIFY_STORE", "SHOPIFY_CLIENT_ID", "SHOPIFY_CLIENT_SECRET"):
        value = environment.get(name)
        if not value:
            raise InvalidSettings(f"{name} is not set. See .env.example")
        values.append(value)
    settings = StoreSettings(*values)
    # The client secret is sent to this address.
    if not _STORE_ADDRESS.fullmatch(settings.store):
        raise InvalidSettings("SHOPIFY_STORE must look like example-store.myshopify.com")
    return settings


def read_protected_names(environment: Mapping[str, str]) -> tuple[str, ...]:
    """The brand and product names that a translation must keep."""
    names = environment.get("TRANSLATION_REVIEW_PROTECTED_NAMES", "").split(",")
    return tuple(name.strip() for name in names if name.strip())


def require_write_access(write: bool, environment: Mapping[str, str]) -> None:
    """Refuse any write not asked for, or aimed at a store other than the allowed one."""
    if not write:
        raise WriteRefused("Nothing is written to a store without --write")
    allowed = environment.get("TRANSLATION_REVIEW_ALLOWED_STORE")
    if not allowed:
        raise WriteRefused("Set TRANSLATION_REVIEW_ALLOWED_STORE to the store that may be changed")
    if environment.get("SHOPIFY_STORE") != allowed:
        raise WriteRefused("SHOPIFY_STORE is not the store in TRANSLATION_REVIEW_ALLOWED_STORE")
