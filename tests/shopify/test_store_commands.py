import re
from html import unescape
from pathlib import Path

import httpx
import pytest
from fake_store import SECRET, STORE, FakeStore
from fastapi import FastAPI
from fastapi.testclient import TestClient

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


@pytest.mark.parametrize("command", ["load", "reset"])
def test_sample_commands_change_the_store_only_with_the_flag(command: str) -> None:
    store = FakeStore()
    main(["sample", "load", "--write"], transport=store)
    store.requests.clear()

    assert main(["sample", command], transport=store) == 0
    assert store.mutations == []

    assert main(["sample", command, "--write"], transport=store) == 0
    assert store.mutations


@pytest.mark.parametrize("command", ["load", "reset"])
def test_sample_commands_never_write_to_a_store_that_is_not_allowed(
    monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    monkeypatch.setenv("TRANSLATION_REVIEW_ALLOWED_STORE", "other-store.myshopify.com")
    store = FakeStore()

    assert main(["sample", command, "--write"], transport=store) == 2
    assert store.token_requests == []


def test_missing_language_has_its_own_exit_code(capsys: pytest.CaptureFixture[str]) -> None:
    store = FakeStore()
    store.locales = ["en", "it"]

    assert main(["sample", "load"], transport=store) == 3
    assert "Dutch" in capsys.readouterr().err


class RecordedServer:
    def __init__(self) -> None:
        self.app: FastAPI | None = None
        self.host = ""

    def __call__(self, app: FastAPI, *, host: str, port: int) -> None:
        self.app, self.host = app, host


@pytest.fixture
def served(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[FakeStore, TestClient]:
    monkeypatch.chdir(tmp_path)
    Path("protected-names.txt").write_text("Nordvik\nAlpenglow\nTarnfell\n", encoding="utf-8")
    store, server = FakeStore(), RecordedServer()
    main(["sample", "load", "--write"], transport=store)
    store.requests.clear()
    # Reading a store does not need it to be the one that may be changed.
    monkeypatch.delenv("TRANSLATION_REVIEW_ALLOWED_STORE")

    assert main(["serve"], run_server=server, transport=store) == 0

    assert server.host == "127.0.0.1"
    assert server.app is not None
    return store, TestClient(server.app, base_url="http://127.0.0.1")


def test_serve_shows_the_store_and_never_changes_it(
    served: tuple[FakeStore, TestClient], tmp_path: Path
) -> None:
    store, client = served
    page = client.get("/").text
    assert "Test mode" in page
    assert STORE in page
    assert "is missing or changed in the translation" in page
    before = page.count("<article")

    item = page.partition("<article")[2].partition("</form>")[0]
    data = {
        name: unescape(value)
        for name, value in re.findall(r'type="hidden" name="(\w+)" value="([^"]*)"', item)
    }
    assert data["product_id"].startswith("gid://shopify/Product/")
    after = client.post("/decisions", data=data | {"action": "approve"})

    assert after.status_code == 200
    assert after.text.count("<article") == before - 1
    assert store.mutations == []
    assert (tmp_path / "var" / f"{STORE}.sqlite3").exists()


@pytest.mark.parametrize("listed", [True, False])
def test_serve_says_once_when_names_are_not_checked(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    listed: bool,
) -> None:
    monkeypatch.chdir(tmp_path)
    if listed:
        Path("protected-names.txt").write_text("Tarnfell\n", encoding="utf-8")
    store, server = FakeStore(), RecordedServer()
    main(["sample", "load", "--write"], transport=store)
    capsys.readouterr()

    assert main(["serve"], run_server=server, transport=store) == 0

    assert server.app is not None
    client = TestClient(server.app, base_url="http://127.0.0.1")
    pages = [client.get("/") for _ in range(2)]
    assert [page.status_code for page in pages] == [200, 200]
    assert ("is missing or changed in the translation" in pages[0].text) is listed
    said = capsys.readouterr().out.count("names are not checked")
    assert said == (0 if listed else 1)


def test_sync_button_shows_a_change_made_in_the_store(
    served: tuple[FakeStore, TestClient],
) -> None:
    store, client = served
    next(iter(store.products.values()))["title"] = "Renamed in the store"
    page = client.get("/").text
    assert "Renamed in the store" not in page
    token = re.search(r'name="csrf_token" value="([^"]+)"', page)
    assert token is not None

    after = client.post("/sync", data={"csrf_token": token[1]})

    assert "Renamed in the store" in after.text
    assert store.mutations == []


@pytest.mark.parametrize("allowed", ["other-store.myshopify.com", ""])
def test_serve_refuses_to_write_to_a_store_that_is_not_allowed_before_any_request(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], allowed: str
) -> None:
    monkeypatch.setenv("TRANSLATION_REVIEW_ALLOWED_STORE", allowed)
    store, server = FakeStore(), RecordedServer()

    assert main(["serve", "--write"], run_server=server, transport=store) == 2
    assert "TRANSLATION_REVIEW_ALLOWED_STORE" in capsys.readouterr().err
    assert store.token_requests == []
    assert server.app is None


def serve(store: FakeStore, *options: str) -> TestClient:
    server = RecordedServer()
    assert main(["serve", *options], run_server=server, transport=store) == 0
    assert server.app is not None
    return TestClient(server.app, base_url="http://127.0.0.1")


def item_named(page: str, name: str) -> str | None:
    """The queue item whose approve button has this name."""
    for item in re.findall(r"<article.*?</article>", page, re.DOTALL):
        if f'aria-label="Approve {name}"' in item:
            return str(item)
    return None


def hidden_fields(html: str) -> dict[str, str]:
    found = re.findall(r'type="hidden" name="(\w+)" value="([^"]*)"', html.partition("</form>")[0])
    return {name: unescape(value) for name, value in found}


def test_approved_translation_returns_when_its_original_changes_until_approved_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    store = FakeStore()
    main(["sample", "load", "--write"], transport=store)
    store.requests.clear()
    name = "Italian title of Nordvik Alpine Parka"
    [product] = [p for p in store.products.values() if p["title"] == "Nordvik Alpine Parka"]

    # An approval in a dry run hides the item only there.
    dry_run = serve(store)
    item = item_named(dry_run.get("/").text, name)
    assert item is not None
    after = dry_run.post("/decisions", data=hidden_fields(item) | {"action": "approve"})
    assert item_named(after.text, name) is None
    assert store.mutations == []

    client = serve(store, "--write")
    page = client.get("/").text
    assert "Live" in page
    assert STORE in page
    item = item_named(page, name)
    assert item is not None
    after = client.post("/decisions", data=hidden_fields(item) | {"action": "approve"})
    assert item_named(after.text, name) is None
    assert product["translations"]["it", "title"]["source"] == "MANUAL"
    assert len(store.mutations) == 1

    product["title"] = "Nordvik Alpine Parka II"
    after = client.post("/sync", data=hidden_fields(page.partition('action="/sync"')[2]))
    item = item_named(after.text, f"{name} II")
    assert item is not None
    assert "Human-reviewed" in item
    assert "changed after" in item

    after = client.post("/decisions", data=hidden_fields(item) | {"action": "approve"})
    assert item_named(after.text, f"{name} II") is None
    after = client.post("/sync", data=hidden_fields(page.partition('action="/sync"')[2]))
    assert item_named(after.text, f"{name} II") is None


def test_serve_reports_a_store_it_cannot_read_before_starting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    store, server = FakeStore(), RecordedServer()
    languages = [{"locale": "en", "primary": True}, {"locale": "it", "primary": False}]
    store.answers = [
        httpx.Response(200, json={"data": {"shopLocales": languages}}),
        httpx.Response(503),
    ]

    assert main(["serve"], run_server=server, transport=store) == 1
    assert "HTTP 503" in capsys.readouterr().err
    assert server.app is None


@pytest.mark.parametrize(("locales", "code"), [(["en", "it"], 0), (["en"], 3), (["de", "it"], 3)])
def test_serve_needs_english_and_one_translation_language(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, locales: list[str], code: int
) -> None:
    monkeypatch.chdir(tmp_path)
    store = FakeStore()
    store.locales = locales

    assert main(["serve"], run_server=RecordedServer(), transport=store) == code
