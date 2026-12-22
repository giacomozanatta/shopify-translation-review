import pytest
from fake_store import FakeStore

from translation_review.shopify.client import StoreError
from translation_review.shopify.verify import verify_store


def run(store: FakeStore) -> tuple[bool, str]:
    lines: list[str] = []
    passed = verify_store(store.client(allow_writes=True), lines.append, sleep=lambda seconds: None)
    return passed, "\n".join(lines)


def test_all_checks_pass_and_the_product_is_deleted() -> None:
    store = FakeStore()

    passed, output = run(store)

    assert passed
    assert output.count("PASS") == 4
    assert "FAIL" not in output
    assert "write_products, write_translations" in output
    assert store.product is not None
    assert store.product["tags"] == ["translation-review-demo"]
    assert store.product["status"] == "DRAFT"
    assert store.deleted == ["gid://shopify/Product/1"]


def test_different_source_values_stop_before_any_change() -> None:
    store = FakeStore()
    store.source_values = ["AI", "HUMAN", "UNKNOWN"]

    passed, output = run(store)

    assert not passed
    assert "AI, HUMAN, UNKNOWN" in output
    assert "AUTO_TRANSLATED, MANUAL, UNKNOWN" in output
    assert store.mutations == []


def test_missing_language_stops_before_any_change() -> None:
    store = FakeStore()
    store.locales = ["en", "nl"]

    passed, output = run(store)

    assert not passed
    assert "Italian" in output
    assert store.mutations == []


def test_source_that_does_not_read_back_fails_and_the_product_is_deleted() -> None:
    store = FakeStore()
    store.kept_source = "MANUAL"

    passed, output = run(store)

    assert not passed
    assert "FAIL: a translation saved as AUTO_TRANSLATED reads back as MANUAL" in output
    assert output.count("PASS") == 3
    assert store.deleted


def test_store_may_take_a_moment_to_mark_a_translation_outdated() -> None:
    store = FakeStore()
    store.reads_until_outdated = 3

    passed, _ = run(store)

    assert passed


def test_translation_never_marked_outdated_fails() -> None:
    store = FakeStore()
    store.reads_until_outdated = 1000

    passed, output = run(store)

    assert not passed
    assert "FAIL" in output
    assert store.deleted


def test_product_is_deleted_when_the_store_refuses_a_step() -> None:
    store = FakeStore()
    store.failing = {"translationsRegister"}

    with pytest.raises(StoreError, match="Refused by the store"):
        run(store)

    assert store.deleted


def test_product_left_behind_is_named() -> None:
    store = FakeStore()
    store.failing = {"productDelete"}

    passed, output = run(store)

    assert not passed
    assert "gid://shopify/Product/1" in output
    assert "by hand" in output
    assert "translation-review-demo" in output
