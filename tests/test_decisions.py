from dataclasses import replace

import pytest

from conftest import NO_WARNINGS, OUTDATED, WRONG_WEIGHT, find
from translation_review.catalogue import Catalogue, Source, TranslationKey
from translation_review.decisions import Decisions, TextChanged, UndoRefused
from translation_review.log import Action, Log, LogEntry, Status, Version
from translation_review.review import fingerprint, queue
from translation_review.stores import SampleStore

AUTOMATIC = Version("<p>Pesa 2,2 kg</p>", Source.AUTO_TRANSLATED)


def shown(decisions: Decisions, key: TranslationKey) -> str:
    translation = find(decisions.catalogue(), key)
    assert translation is not None
    return fingerprint(translation)


def approve(decisions: Decisions, key: TranslationKey) -> LogEntry:
    return decisions.approve(key, shown(decisions, key))


def test_approve_keeps_the_text_and_records_a_person_reviewed_it(decisions: Decisions) -> None:
    entry = approve(decisions, WRONG_WEIGHT)

    assert entry.status is Status.LOCAL
    assert entry.change.action is Action.APPROVE
    assert entry.change.before == AUTOMATIC
    assert entry.change.after == Version(AUTOMATIC.value, Source.MANUAL)


def test_edit_records_the_new_text_as_reviewed_by_a_person(decisions: Decisions) -> None:
    entry = decisions.edit(WRONG_WEIGHT, shown(decisions, WRONG_WEIGHT), "<p>Pesa 1 kg</p>")

    assert entry.change.action is Action.EDIT
    assert entry.change.before == AUTOMATIC
    assert entry.change.after == Version("<p>Pesa 1 kg</p>", Source.MANUAL)
    current = find(decisions.catalogue(), WRONG_WEIGHT)
    assert current is not None
    assert current.value == "<p>Pesa 1 kg</p>"


def test_reject_leaves_the_text_without_a_translation(decisions: Decisions) -> None:
    entry = decisions.reject(WRONG_WEIGHT, shown(decisions, WRONG_WEIGHT))

    assert entry.change.action is Action.REJECT
    assert entry.change.before == AUTOMATIC
    assert entry.change.after is None
    assert find(decisions.catalogue(), WRONG_WEIGHT) is None


def test_decided_translations_leave_the_queue_and_stay_out_after_a_restart(
    decisions: Decisions, catalogue: Catalogue, log: Log
) -> None:
    approve(decisions, WRONG_WEIGHT)
    decisions.reject(NO_WARNINGS, shown(decisions, NO_WARNINGS))

    restarted = Decisions(SampleStore(catalogue), log)
    keys = {item.translation.key for item in queue(restarted.catalogue())}
    assert OUTDATED in keys
    assert not keys & {WRONG_WEIGHT, NO_WARNINGS}


def test_approving_an_outdated_translation_makes_it_current(decisions: Decisions) -> None:
    approve(decisions, OUTDATED)

    current = find(decisions.catalogue(), OUTDATED)
    assert current is not None
    assert not current.outdated


@pytest.mark.parametrize("change", ["original", "translation"])
def test_decision_is_refused_when_the_store_changed_since_it_was_shown(
    decisions: Decisions, catalogue: Catalogue, log: Log, change: str
) -> None:
    seen = shown(decisions, WRONG_WEIGHT)
    current = find(catalogue, WRONG_WEIGHT)
    assert current is not None
    if change == "original":
        changed = replace(current, text=replace(current.text, value="<p>Weighs 3 lb</p>"))
    else:
        changed = replace(current, value="<p>Pesa 3 kg</p>")
    translations = tuple(changed if t is current else t for t in catalogue.translations)
    after_change = Decisions(SampleStore(replace(catalogue, translations=translations)), log)

    with pytest.raises(TextChanged):
        after_change.approve(WRONG_WEIGHT, seen)
    with pytest.raises(TextChanged):
        after_change.edit(WRONG_WEIGHT, seen, "x")
    with pytest.raises(TextChanged):
        after_change.reject(WRONG_WEIGHT, seen)

    assert log.entries() == []


def test_decision_is_refused_when_the_translation_is_gone(decisions: Decisions, log: Log) -> None:
    seen = shown(decisions, WRONG_WEIGHT)
    rejected = decisions.reject(WRONG_WEIGHT, seen)

    with pytest.raises(TextChanged):
        decisions.approve(WRONG_WEIGHT, seen)

    assert log.entries() == [rejected]


def test_undo_restores_the_previous_text_and_source_as_a_new_entry(
    decisions: Decisions, log: Log
) -> None:
    edited = decisions.edit(WRONG_WEIGHT, shown(decisions, WRONG_WEIGHT), "<p>Pesa 1 kg</p>")

    undone = decisions.undo(edited)

    assert undone.change.action is Action.UNDO
    assert undone.change.undoes == edited.id
    assert (undone.change.before, undone.change.after) == (edited.change.after, AUTOMATIC)
    assert log.entries() == [edited, undone]
    current = find(decisions.catalogue(), WRONG_WEIGHT)
    assert current is not None
    assert (current.value, current.source) == (AUTOMATIC.value, AUTOMATIC.source)


def test_undo_of_a_reject_brings_the_translation_back(decisions: Decisions) -> None:
    before = find(decisions.catalogue(), WRONG_WEIGHT)

    decisions.undo(decisions.reject(WRONG_WEIGHT, shown(decisions, WRONG_WEIGHT)))

    assert find(decisions.catalogue(), WRONG_WEIGHT) == before


@pytest.mark.parametrize("action", ["approve", "reject"])
def test_undo_makes_an_outdated_translation_outdated_again(
    decisions: Decisions, action: str
) -> None:
    seen = shown(decisions, OUTDATED)
    decide = decisions.approve if action == "approve" else decisions.reject

    decisions.undo(decide(OUTDATED, seen))

    current = find(decisions.catalogue(), OUTDATED)
    assert current is not None
    assert current.outdated


def test_an_undo_can_be_undone(decisions: Decisions) -> None:
    undone = decisions.undo(decisions.reject(WRONG_WEIGHT, shown(decisions, WRONG_WEIGHT)))

    decisions.undo(undone)

    assert find(decisions.catalogue(), WRONG_WEIGHT) is None


@pytest.mark.parametrize("text", ["<p>Pesa 1,1 kg</p>", AUTOMATIC.value])
def test_undo_is_refused_when_text_or_source_changed_since(
    decisions: Decisions, log: Log, text: str
) -> None:
    first = decisions.edit(WRONG_WEIGHT, shown(decisions, WRONG_WEIGHT), "<p>Pesa 1 kg</p>")
    decisions.edit(WRONG_WEIGHT, shown(decisions, WRONG_WEIGHT), text)
    entries = log.entries()

    with pytest.raises(UndoRefused):
        decisions.undo(first)

    assert log.entries() == entries


def test_undo_is_refused_when_only_the_source_differs(decisions: Decisions, log: Log) -> None:
    approved = approve(decisions, WRONG_WEIGHT)
    decisions.undo(approved)
    entries = log.entries()

    with pytest.raises(UndoRefused):
        decisions.undo(approved)

    assert log.entries() == entries


def test_a_write_to_a_store_cannot_be_undone_locally(decisions: Decisions, log: Log) -> None:
    approved = approve(decisions, WRONG_WEIGHT)
    started = log.record_started(approved.change)

    with pytest.raises(UndoRefused):
        decisions.undo(started)


def test_a_write_to_a_store_does_not_change_the_local_view(decisions: Decisions, log: Log) -> None:
    before = find(decisions.catalogue(), WRONG_WEIGHT)
    approved = approve(decisions, WRONG_WEIGHT)
    decisions.undo(approved)

    log.record_written(log.record_started(approved.change))

    assert find(decisions.catalogue(), WRONG_WEIGHT) == before


class ChangingStore:
    """A store whose texts change while the reviewer reads the page."""

    def __init__(self, catalogue: Catalogue) -> None:
        self.live = self._read = catalogue
        self.refreshed: list[str] = []

    def catalogue(self) -> Catalogue:
        return self._read

    def refresh(self, product_id: str) -> None:
        self.refreshed.append(product_id)
        self._read = self.live


def test_decision_reads_the_product_again_and_is_refused_when_it_changed(
    catalogue: Catalogue, log: Log
) -> None:
    store = ChangingStore(catalogue)
    decisions = Decisions(store, log)
    seen = shown(decisions, WRONG_WEIGHT)
    current = find(catalogue, WRONG_WEIGHT)
    assert current is not None
    changed = replace(current, value="<p>Pesa 3 kg</p>")
    translations = tuple(changed if t is current else t for t in catalogue.translations)
    store.live = replace(catalogue, translations=translations)
    assert shown(decisions, WRONG_WEIGHT) == seen

    with pytest.raises(TextChanged):
        decisions.approve(WRONG_WEIGHT, seen)

    assert store.refreshed == ["coat"]
    assert log.entries() == []
    assert find(decisions.catalogue(), WRONG_WEIGHT) == changed


def test_undo_reads_the_product_again(catalogue: Catalogue, log: Log) -> None:
    store = ChangingStore(catalogue)
    decisions = Decisions(store, log)
    approved = approve(decisions, WRONG_WEIGHT)
    store.refreshed.clear()

    decisions.undo(approved)

    assert store.refreshed == ["coat"]
