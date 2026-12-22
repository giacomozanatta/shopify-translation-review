import pytest
from fake_store import SECRET, STORE, FakeStore

from translation_review.cli import main


@pytest.fixture(autouse=True)
def environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SHOPIFY_STORE", STORE)
    monkeypatch.setenv("SHOPIFY_CLIENT_ID", "fake-client-id")
    monkeypatch.setenv("SHOPIFY_CLIENT_SECRET", SECRET)
    monkeypatch.setenv("TRANSLATION_REVIEW_ALLOWED_STORE", STORE)


def test_passing_checks_exit_cleanly(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["verify-store", "--write"], transport=FakeStore()) == 0
    assert "PASS" in capsys.readouterr().out


def test_failing_checks_exit_with_an_error() -> None:
    store = FakeStore()
    store.source_values = ["AI", "HUMAN"]

    assert main(["verify-store", "--write"], transport=store) == 1


def test_missing_variable_is_named_before_any_request(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("SHOPIFY_CLIENT_SECRET")
    store = FakeStore()

    assert main(["verify-store", "--write"], transport=store) == 2
    assert "SHOPIFY_CLIENT_SECRET" in capsys.readouterr().err
    assert store.token_requests == []


@pytest.mark.parametrize("allowed", ["other-store.myshopify.com", ""])
def test_writing_to_a_store_that_is_not_allowed_is_refused_before_any_request(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], allowed: str
) -> None:
    monkeypatch.setenv("TRANSLATION_REVIEW_ALLOWED_STORE", allowed)
    store = FakeStore()

    assert main(["verify-store", "--write"], transport=store) == 2
    assert "TRANSLATION_REVIEW_ALLOWED_STORE" in capsys.readouterr().err
    assert store.token_requests == []


def test_checks_are_refused_without_the_write_flag(capsys: pytest.CaptureFixture[str]) -> None:
    store = FakeStore()

    assert main(["verify-store"], transport=store) == 2
    assert "--write" in capsys.readouterr().err
    assert store.token_requests == []


def test_unapproved_scope_has_its_own_exit_code(capsys: pytest.CaptureFixture[str]) -> None:
    store = FakeStore()
    store.scopes += ",read_orders"

    assert main(["verify-store", "--write"], transport=store) == 4
    assert "read_orders" in capsys.readouterr().err


def test_store_error_is_one_line(capsys: pytest.CaptureFixture[str]) -> None:
    store = FakeStore()
    store.failing = {"productCreate"}

    assert main(["verify-store", "--write"], transport=store) == 1
    assert capsys.readouterr().err == "productCreate: id: Refused by the store\n"
