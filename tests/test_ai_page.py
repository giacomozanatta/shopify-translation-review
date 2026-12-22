import re
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fakes import FakeModel, answer, failing
from fastapi.testclient import TestClient
from httpx import Response

from conftest import NO_WARNINGS, WRONG_WEIGHT, EditableStore, find
from test_web import form, items, message, token, words
from translation_review.ai.results import Results
from translation_review.ai.run import Checker
from translation_review.catalogue import Catalogue, TranslationKey
from translation_review.decisions import Decisions
from translation_review.log import Log
from translation_review.review import queue, texts_of
from translation_review.web.app import Mode, create_app

UNSURE = answer(meaning="unsure", translation_quotes=("Pesa",))


@pytest.fixture
def model() -> FakeModel:
    return FakeModel()


@pytest.fixture
def checker(model: FakeModel, tmp_path: Path) -> Checker:
    return Checker(model, Results(tmp_path / "ai.sqlite3"))


@pytest.fixture
def client(decisions: Decisions, checker: Checker) -> Iterator[TestClient]:
    app = create_app(
        decisions, Mode.TEST, "Example store", ai_results=checker.results, checker=checker
    )
    with TestClient(app, base_url="http://127.0.0.1") as client:
        yield client


def check_one(
    client: TestClient, decisions: Decisions, key: TranslationKey, **more: str
) -> Response:
    page: Response = client.post("/ai/check", data=form(client, decisions, key) | more)
    return page


def start(client: TestClient, calls: int, **filters: str) -> Response:
    data = {"csrf_token": token(client), "calls": str(calls)} | filters
    page: Response = client.post("/ai/run", data=data)
    return page


def test_item_is_checked_and_shown_first_with_its_result(
    client: TestClient, decisions: Decisions, model: FakeModel
) -> None:
    model.reply = lambda text: answer()
    before = items(client.get("/"))
    assert all("Check with Claude" in item for item in before)
    assert all("Sends the text to Anthropic" in item for item in before)

    page = check_one(client, decisions, NO_WARNINGS)

    first = items(page)[0]
    assert "Checked with Claude" in message(page)
    assert '<details class="body" open>' in first
    assert "AI check: nothing found" in words(first)
    assert "Check with Claude" not in first
    assert len(items(page)) == len(before)
    assert len(model.asked) == 1


def test_current_result_is_not_asked_for_again(
    client: TestClient, decisions: Decisions, model: FakeModel
) -> None:
    check_one(client, decisions, NO_WARNINGS)
    check_one(client, decisions, NO_WARNINGS)

    assert len(model.asked) == 1


def test_failed_check_says_why_and_can_be_repeated(
    client: TestClient, decisions: Decisions, model: FakeModel
) -> None:
    model.reply = failing

    page = check_one(client, decisions, NO_WARNINGS)

    assert "Not checked" in message(page)
    first = items(page)[0]
    assert "AI check not run: Claude Code is not signed in" in words(first)
    assert "Check with Claude" in first


def test_text_that_changed_is_shown_again_and_not_sent(
    catalogue: Catalogue, log: Log, checker: Checker, model: FakeModel
) -> None:
    store = EditableStore(catalogue)
    decisions = Decisions(store, log)
    app = create_app(
        decisions, Mode.TEST, "Example store", ai_results=checker.results, checker=checker
    )
    client = TestClient(app, base_url="http://127.0.0.1")
    data = form(client, decisions, NO_WARNINGS)

    page = client.post("/ai/check", data=data | {"fingerprint": "of an earlier text"})

    assert "changed in the meantime" in message(page)
    assert model.asked == []


def test_other_pages_answer_while_an_item_is_checked(
    client: TestClient, decisions: Decisions, model: FakeModel, log: Log
) -> None:
    started, go_on = threading.Event(), threading.Event()

    def reply(text: str) -> dict[str, Any]:
        started.set()
        go_on.wait(10)
        return answer()

    model.reply = reply
    check = threading.Thread(target=check_one, args=(client, decisions, NO_WARNINGS))
    check.start()
    assert started.wait(10)

    data = form(client, decisions, WRONG_WEIGHT) | {"action": "approve"}
    assert client.post("/decisions", data=data).status_code == 200
    assert len(log.entries()) == 1
    go_on.set()
    check.join()


def test_check_all_says_how_many_calls_it_makes_and_waits(
    client: TestClient, decisions: Decisions, model: FakeModel
) -> None:
    waiting = len(queue(decisions.catalogue()))
    link = re.search(r'<a class="button" href="([^"]+)">Check all</a>', client.get("/").text)
    assert link is not None

    page = client.get(link[1].replace("&amp;", "&"))

    assert f"{waiting} calls to Claude" in words(page.text)
    assert "to Anthropic" in page.text
    assert model.asked == []


def test_check_all_checks_only_what_the_filters_show(
    client: TestClient, decisions: Decisions, model: FakeModel, checker: Checker
) -> None:
    shown = len(items(client.get("/?language=nl")))
    assert 0 < shown < len(items(client.get("/")))

    page = start(client, shown, language="nl")
    checker.wait()

    assert "language=nl" in str(page.url)
    assert len(model.asked) == shown
    assert all('"translation_language": "nl"' in text for text in model.asked)
    done = words(client.get("/?view=check&language=nl").text)
    assert f"{shown} checked, 0 failed, 0 left" in done
    assert "Everything shown has a result" in done


def test_other_number_of_calls_than_confirmed_starts_nothing(
    client: TestClient, model: FakeModel, checker: Checker
) -> None:
    page = start(client, 1)

    assert checker.run is None
    assert model.asked == []
    assert "calls to Claude" in page.text


def test_progress_reloads_itself_and_can_be_stopped_from_every_page(
    client: TestClient, decisions: Decisions, model: FakeModel, checker: Checker
) -> None:
    go_on = threading.Event()

    def reply(text: str) -> dict[str, Any]:
        go_on.wait(10)
        return answer()

    model.reply = reply
    waiting = len(queue(decisions.catalogue()))
    progress = start(client, waiting)
    others = [client.get("/"), client.get("/?view=missing"), client.get("/?view=history")]

    assert 'http-equiv="refresh"' in progress.text
    assert f"0 of {waiting}" in words(progress.text)
    for page in others:
        assert 'http-equiv="refresh"' not in page.text
        assert f"Checking with Claude: 0 of {waiting}" in message(page)
        assert 'action="/ai/stop"' in page.text

    stopping = client.post("/ai/stop", data={"csrf_token": token(client)})
    assert "Stopping" in stopping.text
    go_on.set()
    checker.wait()

    stopped = client.get("/?view=check")
    assert 'http-equiv="refresh"' not in stopped.text
    assert "Stopped" in stopped.text
    assert len(model.asked) <= 2


@pytest.mark.parametrize("path", ["/ai/check", "/ai/run", "/ai/stop"])
def test_check_without_the_page_token_calls_nothing(
    client: TestClient, decisions: Decisions, model: FakeModel, path: str
) -> None:
    data = form(client, decisions, NO_WARNINGS) | {"csrf_token": "guess", "calls": "1"}

    assert client.post(path, data=data).status_code == 403
    assert model.asked == []


def test_recorded_results_are_shown_without_any_way_to_call_the_model(
    decisions: Decisions, checker: Checker
) -> None:
    translation = find(decisions.catalogue(), NO_WARNINGS)
    assert translation is not None
    checker.check(texts_of(translation))
    app = create_app(decisions, Mode.DEMO, "Example store", ai_results=checker.results)
    client = TestClient(app, base_url="http://127.0.0.1")

    page = client.get("/")

    assert "AI check: nothing found" in words(page.text)
    assert "Check with Claude" not in page.text
    assert "Check all" not in page.text
    assert client.get("/?view=check").status_code == 404
    assert client.post("/ai/check").status_code == 404
