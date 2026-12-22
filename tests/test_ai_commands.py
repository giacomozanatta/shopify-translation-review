import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fake_store import SECRET, STORE, FakeStore
from fakes import FakeModel, answer, fact, failing
from fastapi.testclient import TestClient

from translation_review.ai.scoring import sample_cases
from translation_review.cli import main
from translation_review.sample_data import load_catalogue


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


def test_recorded_results_of_the_sample_data_can_be_read_back(tmp_path: Path) -> None:
    path = tmp_path / "recorded.json"

    assert main(["evaluate", "--ai", "--record", str(path)], model=FakeModel(swapped)) == 0

    recorded = {entry["texts_digest"] for entry in json.loads(path.read_text(encoding="utf-8"))}
    samples = sample_cases(load_catalogue())
    assert {case.texts.digest for case in samples} == recorded


def test_recording_needs_the_model() -> None:
    with pytest.raises(SystemExit):
        main(["evaluate", "--record", "recorded.json"])


def test_demo_shows_a_recorded_result_for_every_sample_translation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    server, model = Server(), FakeModel()

    main(["demo"], run_server=server, model=model)
    page = server.page.get("/").text

    assert "AI check: shell, material" in page
    assert "AI check not run" not in page
    assert model.asked == []


def corrected(text: str) -> dict[str, Any]:
    asked = json.loads(text)
    if "problems" not in asked:
        return answer()
    return {"text": asked["original"], "change": "Rewritten."}


def test_evaluation_of_corrections_reports_and_records_them(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "drafts.json"
    model = FakeModel(corrected, cost=0.01)

    assert main(["evaluate", "--fix", "--record", str(path)], model=model, writer=model) == 0

    printed = capsys.readouterr().out
    assert "17 planted errors" in printed
    assert "words kept" in printed
    recorded = json.loads(path.read_text(encoding="utf-8"))
    count = len({case.texts.digest for case in sample_cases(load_catalogue()) if case.errors})
    assert len(recorded["drafts"]) == len(recorded["results"]) == count


def test_demo_shows_recorded_drafts_and_forgets_discarded_ones(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    server, model = Server(), FakeModel()

    main(["demo"], run_server=server, model=model)
    page = server.page.get("/").text

    assert page.count("Draft by Claude") > 5
    assert "Fix with Claude" not in page
    assert "touchscreen" in page
    assert model.asked == []


def test_live_page_offers_the_check_only_when_started_with_it(store: FakeStore) -> None:
    assert "Check with Claude" in page_of(store, "--ai")
    assert "Check with Claude" not in page_of(store)


def test_evaluation_without_the_option_calls_no_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[Callable[..., Any]] = []
    model = FakeModel()
    monkeypatch.setattr(model, "answer", asked.append)

    main(["evaluate"], model=model)

    assert asked == []
