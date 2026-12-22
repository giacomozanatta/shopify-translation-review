import pytest

from translation_review.config import (
    InvalidSettings,
    StoreSettings,
    WriteRefused,
    read_protected_names,
    read_store_settings,
    require_write_access,
)

STORE = "example-store.myshopify.com"
ALLOWED = {"SHOPIFY_STORE": STORE, "TRANSLATION_REVIEW_ALLOWED_STORE": STORE}


def test_writing_is_accepted_for_the_allowed_store() -> None:
    require_write_access(True, ALLOWED)


def test_writing_is_refused_without_the_flag() -> None:
    with pytest.raises(WriteRefused, match="--write"):
        require_write_access(False, ALLOWED)


@pytest.mark.parametrize(
    "environment",
    [
        {"SHOPIFY_STORE": STORE},
        {"SHOPIFY_STORE": "", "TRANSLATION_REVIEW_ALLOWED_STORE": ""},
        {},
    ],
)
def test_writing_is_refused_when_no_store_is_allowed(environment: dict[str, str]) -> None:
    with pytest.raises(WriteRefused, match="TRANSLATION_REVIEW_ALLOWED_STORE"):
        require_write_access(True, environment)


@pytest.mark.parametrize("store", ["other-store.myshopify.com", STORE.upper(), f"{STORE} ", None])
def test_writing_is_refused_for_any_other_store(store: str | None) -> None:
    environment = {"TRANSLATION_REVIEW_ALLOWED_STORE": STORE}
    if store is not None:
        environment["SHOPIFY_STORE"] = store

    with pytest.raises(WriteRefused, match="SHOPIFY_STORE"):
        require_write_access(True, environment)


SETTINGS = {
    "SHOPIFY_STORE": STORE,
    "SHOPIFY_CLIENT_ID": "fake-client-id",
    "SHOPIFY_CLIENT_SECRET": "fake-client-secret",
}


def test_store_settings_are_read_from_the_environment() -> None:
    assert read_store_settings(SETTINGS) == StoreSettings(
        STORE, "fake-client-id", "fake-client-secret"
    )


@pytest.mark.parametrize("name", list(SETTINGS))
@pytest.mark.parametrize("value", [None, ""])
def test_missing_setting_is_named(name: str, value: str | None) -> None:
    environment = {key: setting for key, setting in SETTINGS.items() if key != name}
    if value is not None:
        environment[name] = value

    with pytest.raises(InvalidSettings, match=name):
        read_store_settings(environment)


@pytest.mark.parametrize(
    "store",
    [
        "https://example-store.myshopify.com",
        "example.com",
        "attacker.example/.myshopify.com",
        "example-store.myshopify.com.attacker.example",
        "example-store.myshopify.com\n",
    ],
)
def test_credentials_are_only_for_a_shopify_store_address(store: str) -> None:
    with pytest.raises(InvalidSettings, match="SHOPIFY_STORE"):
        read_store_settings(SETTINGS | {"SHOPIFY_STORE": store})


@pytest.mark.parametrize(
    ("value", "names"),
    [
        (None, ()),
        ("", ()),
        ("Nordvik", ("Nordvik",)),
        (" Nordvik , Alp & Co,, ", ("Nordvik", "Alp & Co")),
    ],
)
def test_protected_names_are_optional_and_separated_by_commas(
    value: str | None, names: tuple[str, ...]
) -> None:
    environment = {} if value is None else {"TRANSLATION_REVIEW_PROTECTED_NAMES": value}

    assert read_protected_names(environment) == names
