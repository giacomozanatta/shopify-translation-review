import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fake_store import SECRET, STORE, FakeStore
from fakes import FakeModel, answer, fact, failing
from fastapi.testclient import TestClient

from translation_review.cli import main


class Server:
    page: TestClient

    def __call__(self, app: Any, *, host: str, port: int) -> None:  # noqa: ANN401
        self.page = TestClient(app, base_url="http://127.0.0.1")


@pytest.fixture
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FakeStore:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SHOPIFY_STORE", STORE)
    monkeypatch.setenv("SHOPIFY_CLIENT_ID", "fake")
    monkeypatch.setenv("SHOPIFY_CLIENT_SECRET", SECRET)
    monkeypatch.setenv("TRANSLATION_REVIEW_ALLOWED_STORE", STORE)
    fake = FakeStore()
    main(["sample", "load", "--write"], transport=fake)
    fake.requests.clear()
    return fake


def swapped(text: str) -> dict[str, Any]:
    if "Esterno in lana" not in json.loads(text)["translation"]:
        return answer()
    shell = fact("shell", "material", "cotton", "", "Cotton shell")
    return answer([shell], [shell | {"value": "wool", "quote": "Esterno in lana"}])


def page_of(store: FakeStore, *options: str) -> str:
    server = Server()
    assert main(["serve", *options], run_server=server, transport=store) == 0
    page: str = server.page.get("/").text
    return page


def test_queue_is_checked_once_and_shown_on_the_page(
    store: FakeStore, capsys: pytest.CaptureFixture[str]
) -> None:
    model = FakeModel(swapped)

    assert main(["ai-check"], transport=store, model=model) == 0

    printed = capsys.readouterr().out
    count = len(model.asked)
    assert f"{count} translations to check, 0 already checked" in printed
    assert "sent to Anthropic" in printed
    assert store.mutations == []

    assert main(["ai-check"], transport=store, model=model) == 0
    assert len(model.asked) == count
    assert f"0 translations to check, {count} already checked" in capsys.readouterr().out

    page = page_of(store, "--ai")
    assert "AI check: shell, material" in page
    assert "AI check: nothing found" in page
    assert "fake-model" in page
    assert "AI check not run" not in page


def test_page_says_nothing_about_the_check_unless_it_is_started_with_it(store: FakeStore) -> None:
    main(["ai-check"], transport=store, model=FakeModel(swapped))

    assert "AI check" not in page_of(store)


def test_failures_are_named_and_never_shown_as_checked(
    store: FakeStore, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["ai-check"], transport=store, model=FakeModel(failing)) == 1
    assert "Claude Code is not signed in" in capsys.readouterr().out

    page = page_of(store, "--ai")
    assert "AI check not run: Claude Code is not signed in" in page
    assert "nothing found" not in page


def test_evaluation_with_the_model_reports_both_groups(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["evaluate"]) == 0
    rules = capsys.readouterr().out

    assert main(["evaluate", "--ai"], model=FakeModel(swapped)) == 0

    printed = capsys.readouterr().out
    assert printed.startswith(rules)
    assert printed.count("Rules and AI check") == 3
    assert "Kept apart" in printed
    assert "fake-model" in printed


def test_evaluation_without_the_option_calls_no_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[Callable[..., Any]] = []
    model = FakeModel()
    monkeypatch.setattr(model, "answer", asked.append)

    main(["evaluate"], model=model)

    assert asked == []
