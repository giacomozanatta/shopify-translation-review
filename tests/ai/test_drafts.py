import json
from pathlib import Path
from typing import Any

import pytest
from fakes import FakeModel, answer, failing

from translation_review.ai.drafts import Drafter, Drafts
from translation_review.ai.results import Results
from translation_review.ai.run import Checker
from translation_review.catalogue import Field, Locale, ProductText, Source, Translation
from translation_review.review import review, texts_of

ORIGINAL = ProductText("coat", "Coat", 0, Field.DESCRIPTION, "<p>Weighs 2.2 lb</p>", "digest")
ITEM = review(
    Translation(ORIGINAL, Locale.IT, "<p>Pesa 2,2 kg</p>", Source.AUTO_TRANSLATED, outdated=True),
    ["Nordvik"],
)
FIXED = {"text": "<p>Pesa 1 kg</p>", "change": "The weight is converted."}


@pytest.fixture
def drafts(tmp_path: Path) -> Drafts:
    return Drafts(tmp_path / "log.sqlite3")


def drafter(drafts: Drafts, tmp_path: Path, writer: FakeModel, reader: FakeModel) -> Drafter:
    return Drafter(writer, drafts, Checker(reader, Results(tmp_path / "log.sqlite3")))


def test_model_gets_both_texts_as_written_the_problems_and_the_names(
    drafts: Drafts, tmp_path: Path
) -> None:
    writer = FakeModel(lambda text: FIXED)

    drafter(drafts, tmp_path, writer, FakeModel()).fix(ITEM, ["Nordvik"])

    assert json.loads(writer.asked[0]) == {
        "original_language": "en",
        "translation_language": "it",
        "original": "<p>Weighs 2.2 lb</p>",
        "translation": "<p>Pesa 2,2 kg</p>",
        "problems": [warning.reason for warning in ITEM.warnings],
        "names_to_keep": ["Nordvik"],
    }


def test_draft_is_saved_and_checked_as_a_translation_of_the_same_original(
    drafts: Drafts, tmp_path: Path
) -> None:
    reader = FakeModel(cost=0.01)

    drafter(drafts, tmp_path, FakeModel(lambda text: FIXED, cost=0.02), reader).fix(ITEM, [])

    [draft] = drafts.latest().values()
    assert draft.texts_digest == texts_of(ITEM.translation).digest
    assert (draft.text, draft.change) == (FIXED["text"], FIXED["change"])
    assert (draft.model, draft.version, draft.cost) == ("fake-model", 1, 0.02)
    [asked] = reader.asked
    assert "Pesa 1 kg" in asked
    [result] = Results(tmp_path / "log.sqlite3").latest().values()
    assert result.cost == 0.01


@pytest.mark.parametrize("reply", [{"text": "  ", "change": ""}, {"text": 3}, {}])
def test_answer_without_a_text_is_a_failure(
    drafts: Drafts, tmp_path: Path, reply: dict[str, Any]
) -> None:
    reader = FakeModel()

    drafter(drafts, tmp_path, FakeModel(lambda text: reply), reader).fix(ITEM, [])

    [draft] = drafts.latest().values()
    assert draft.text is None
    assert draft.error == "no text in the answer"
    assert reader.asked == []


def test_failure_keeps_its_reason(drafts: Drafts, tmp_path: Path) -> None:
    drafter(drafts, tmp_path, FakeModel(failing), FakeModel()).fix(ITEM, [])

    [draft] = drafts.latest().values()
    assert draft.error == "Claude Code is not signed in"


def test_unchanged_text_is_not_checked_again(drafts: Drafts, tmp_path: Path) -> None:
    reader = FakeModel(lambda text: answer())
    same = {"text": ITEM.translation.value, "change": "Nothing is wrong."}

    drafter(drafts, tmp_path, FakeModel(lambda text: same), reader).fix(ITEM, [])

    assert reader.asked == []


def test_newest_draft_counts_until_it_is_dismissed(drafts: Drafts, tmp_path: Path) -> None:
    for text in ("first", "second"):
        reply = {"text": text, "change": ""}
        writer = FakeModel(lambda _, reply=reply: reply)  # type: ignore[misc]
        drafter(drafts, tmp_path, writer, FakeModel()).fix(ITEM, [])
    [draft] = drafts.latest().values()
    assert draft.text == "second"

    drafts.dismiss(draft)

    assert drafts.latest() == {}


def test_recorded_drafts_are_added_only_where_there_never_was_one(
    drafts: Drafts, tmp_path: Path
) -> None:
    drafter(drafts, tmp_path, FakeModel(lambda text: FIXED), FakeModel()).fix(ITEM, [])
    [recorded] = drafts.latest().values()
    other = Drafts(tmp_path / "demo.sqlite3")

    other.add_new([recorded])
    [copied] = other.latest().values()
    other.dismiss(copied)
    other.add_new([recorded])

    assert copied.text == recorded.text
    assert other.latest() == {}
