import pytest

from translation_review.config import WriteRefused, require_write_access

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
