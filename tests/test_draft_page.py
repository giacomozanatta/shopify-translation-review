import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from fakes import FakeModel, answer, failing
from fastapi.testclient import TestClient
from httpx import Response

from conftest import NO_WARNINGS, WRONG_WEIGHT, EditableStore, find
from test_web import form, items, message, words
from translation_review.ai.drafts import Drafter, Drafts
from translation_review.ai.results import Results
from translation_review.ai.run import Checker
from translation_review.catalogue import Source
from translation_review.decisions import StoreDecisions
from translation_review.log import DraftUse, Log
from translation_review.web.app import Mode, create_app

FIXED = {"text": "<p>Pesa 1 kg</p>", "change": "The weight is converted."}


@pytest.fixture
def writer() -> FakeModel:
    return FakeModel(lambda text: FIXED, cost=0.02)


@pytest.fixture
def client(writing: StoreDecisions, writer: FakeModel, tmp_path: Path) -> Iterator[TestClient]:
    results = Results(tmp_path / "ai.sqlite3")
    checker = Checker(FakeModel(lambda text: answer(), cost=0.01), results)
    drafts = Drafts(tmp_path / "ai.sqlite3")
    app = create_app(
        writing,
        Mode.LIVE,
        "Example store",
        ai_results=results,
        checker=checker,
        drafts=drafts,
        drafter=Drafter(writer, drafts, checker),
    )
    with TestClient(app, base_url="http://127.0.0.1") as client:
        yield client


def fix(client: TestClient, writing: StoreDecisions) -> Response:
    page: Response = client.post("/ai/fix", data=form(client, writing, WRONG_WEIGHT))
    return page


def decide(client: TestClient, page: Response, action: str, **more: str) -> Response:
    [draft_id] = set(re.findall(r'name="draft_id" value="(\d+)"', page.text))
    fields = dict(re.findall(r'type="hidden" name="(\w+)" value="([^"]*)"', items(page)[0]))
    data = fields | {"draft_id": draft_id, "action": action} | more
    answered: Response = client.post("/ai/draft", data=data)
    return answered


def test_fix_is_offered_only_where_there_is_a_warning(client: TestClient) -> None:
    for item in items(client.get("/")):
        assert ("Fix with Claude" in item) is ("No warnings found" not in item)


def test_draft_is_shown_with_its_changes_and_warnings_and_nothing_is_written(
    client: TestClient, writing: StoreDecisions, editable: EditableStore, log: Log
) -> None:
    page = fix(client, writing)

    first = items(page)[0]
    assert "Draft by Claude" in words(first)
    assert "The weight is converted." in first
    assert "<del>2,2</del>" in first
    assert "<ins>1</ins>" in first
    assert "No warnings found" in words(first)
    assert "AI check: nothing found" in words(first)
    assert "about $0.02" in first
    assert editable.writes == []
    assert log.entries() == []


def test_actions_of_an_item_with_a_draft_are_about_the_draft(
    client: TestClient, writing: StoreDecisions
) -> None:
    first = items(fix(client, writing))[0]

    buttons = re.findall(r"<(?:button|summary)[^>]*>([^<\n]+)</", first)
    assert buttons == ["Approve draft", "Edit draft", "Save", "Discard"]


def test_approved_draft_is_saved_like_an_edit_and_named_in_the_history(
    client: TestClient, writing: StoreDecisions, editable: EditableStore, log: Log
) -> None:
    page = decide(client, fix(client, writing), "approve")

    saved = find(editable.live, WRONG_WEIGHT)
    assert saved is not None
    assert (saved.value, saved.source) == (FIXED["text"], Source.MANUAL)
    assert "Undo" in message(page)
    assert log.entries()[-1].change.draft is DraftUse.UNCHANGED
    assert "Drafted by Claude" in client.get("/?view=history").text


def test_draft_does_not_come_back_after_an_undo(
    client: TestClient, writing: StoreDecisions, log: Log
) -> None:
    page = decide(client, fix(client, writing), "approve")
    token = re.findall(r'name="csrf_token" value="([^"]+)"', page.text)[0]

    client.post("/undo", data={"csrf_token": token, "entry_id": str(log.entries()[-1].id)})

    page = client.get("/")
    assert "2,2 kg" in page.text
    assert "Draft by Claude" not in page.text


def test_edited_draft_says_that_the_reviewer_changed_it(
    client: TestClient, writing: StoreDecisions, editable: EditableStore, log: Log
) -> None:
    decide(client, fix(client, writing), "edit", value="<p>Pesa 1,0 kg</p>")

    saved = find(editable.live, WRONG_WEIGHT)
    assert saved is not None
    assert saved.value == "<p>Pesa 1,0 kg</p>"
    assert log.entries()[-1].change.draft is DraftUse.CHANGED
    assert "Drafted by Claude, changed by the reviewer" in client.get("/?view=history").text


def test_discarded_draft_leaves_the_translation_as_it_was(
    client: TestClient, writing: StoreDecisions, editable: EditableStore, log: Log
) -> None:
    page = decide(client, fix(client, writing), "discard")

    assert "Draft by Claude" not in page.text
    assert "Fix with Claude" in items(page)[0]
    assert editable.writes == []
    assert log.entries() == []


def test_only_the_draft_that_was_shown_can_be_approved(
    client: TestClient, writing: StoreDecisions, writer: FakeModel, editable: EditableStore
) -> None:
    shown = fix(client, writing)
    writer.reply = lambda text: {"text": "<p>Pesa 7 kg</p>", "change": ""}
    fix(client, writing)

    page = decide(client, shown, "approve")

    assert "Not saved" in message(page)
    assert "7 kg" in items(page)[0]
    assert editable.writes == []


def test_failure_says_why_there_is_no_draft(
    client: TestClient, writing: StoreDecisions, writer: FakeModel
) -> None:
    writer.reply = failing

    page = fix(client, writing)

    first = items(page)[0]
    assert "No draft: Claude Code is not signed in" in words(first)
    assert "Fix with Claude" in first
    assert "Approve draft" not in first


def test_same_text_is_shown_as_no_change(
    client: TestClient, writing: StoreDecisions, writer: FakeModel
) -> None:
    writer.reply = lambda text: {"text": "<p>Pesa 2,2 kg</p>", "change": "It is right."}

    first = items(fix(client, writing))[0]

    assert "Claude suggests no change" in words(first)
    assert "Approve draft" not in first


def test_markup_in_a_draft_is_escaped_and_warned_about(
    client: TestClient, writing: StoreDecisions, writer: FakeModel
) -> None:
    text = "<p>Pesa 1 kg</p><script>alert(2)</script>"
    writer.reply = lambda _: {"text": text, "change": "<script>alert(3)</script>"}

    page = fix(client, writing)

    assert "<script" not in page.text
    assert "A script was added" in items(page)[0]


@pytest.mark.parametrize("path", ["/ai/fix", "/ai/draft"])
def test_draft_routes_need_the_page_token(
    client: TestClient, writing: StoreDecisions, writer: FakeModel, path: str
) -> None:
    data = form(client, writing, WRONG_WEIGHT) | {"draft_id": "1", "action": "approve"}

    assert client.post(path, data=data | {"csrf_token": "guess"}).status_code == 403
    assert writer.asked == []


def test_item_without_warnings_cannot_be_fixed(
    client: TestClient, writing: StoreDecisions, writer: FakeModel
) -> None:
    client.post("/ai/fix", data=form(client, writing, NO_WARNINGS))

    assert writer.asked == []


def test_check_all_shows_an_estimated_cost_that_is_not_a_bill(
    client: TestClient, writing: StoreDecisions
) -> None:
    client.post("/ai/check", data=form(client, writing, NO_WARNINGS))

    page = words(client.get("/?view=check").text)

    calls = int(re.findall(r"makes (\d+) call", page)[0])
    assert f"about ${calls * 0.01:.2f}" in page
    assert "not a bill" in page
