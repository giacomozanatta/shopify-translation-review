from dataclasses import replace

import pytest

from conftest import NO_WARNINGS, OUTDATED, WRONG_WEIGHT, find
from translation_review.catalogue import Catalogue, Source, Translation, TranslationKey
from translation_review.decisions import Decisions, TextChanged, UndoRefused
from translation_review.log import Action, Change, Log, LogEntry, Status, Version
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


def with_original(catalogue: Catalogue, key: TranslationKey, value: str) -> Catalogue:
    """The store after someone changed an original there."""
    current = find(catalogue, key)
    assert current is not None
    text = replace(current.text, value=value, digest=f"digest of {value}")
    return replace(
        catalogue,
        texts=tuple(text if t == current.text else t for t in catalogue.texts),
        translations=tuple(
            replace(t, text=text, outdated=True) if t.text == current.text else t
            for t in catalogue.translations
        ),
    )


def with_translation(
    catalogue: Catalogue, key: TranslationKey, value: str, source: Source = Source.AUTO_TRANSLATED
) -> Catalogue:
    """The store after someone, or the automatic translation, changed a translation there."""
    return replace(
        catalogue,
        translations=tuple(
            replace(t, value=value, source=source) if t.key == key else t
            for t in catalogue.translations
        ),
    )


def without_translation(catalogue: Catalogue, key: TranslationKey) -> Catalogue:
    return replace(catalogue, translations=tuple(t for t in catalogue.translations if t.key != key))


def decide(decisions: Decisions, action: str) -> LogEntry:
    seen = shown(decisions, WRONG_WEIGHT)
    if action == "approve":
        return decisions.approve(WRONG_WEIGHT, seen)
    if action == "edit":
        return decisions.edit(WRONG_WEIGHT, seen, "<p>Pesa 1 kg</p>")
    return decisions.reject(WRONG_WEIGHT, seen)


def in_queue(decisions: Decisions) -> tuple[Translation, set[str]] | None:
    """The translation as listed in the queue, with the kinds of its warnings."""
    for item in queue(decisions.catalogue()):
        if item.translation.key == WRONG_WEIGHT:
            return item.translation, {warning.kind.name for warning in item.warnings}
    return None


@pytest.mark.parametrize("action", ["approve", "edit", "reject"])
def test_item_returns_to_the_queue_when_its_original_changes(
    catalogue: Catalogue, log: Log, action: str
) -> None:
    store = ChangingStore(catalogue)
    decisions = Decisions(store, log)
    entry = decide(decisions, action)
    assert in_queue(decisions) is None

    store.live = with_original(catalogue, WRONG_WEIGHT, "<p>Weighs 2.2 kg</p>")
    store.refresh("coat")

    listed = in_queue(decisions)
    assert listed is not None
    translation, warnings = listed
    assert translation == find(store.live, WRONG_WEIGHT)
    assert translation.text.value == "<p>Weighs 2.2 kg</p>"
    assert warnings == {"OUTDATED"}
    assert log.entries() == [entry]


@pytest.mark.parametrize("action", ["approve", "edit", "reject"])
def test_item_returns_to_the_queue_when_its_translation_changes(
    catalogue: Catalogue, log: Log, action: str
) -> None:
    store = ChangingStore(catalogue)
    decisions = Decisions(store, log)
    entry = decide(decisions, action)
    assert in_queue(decisions) is None

    store.live = with_translation(catalogue, WRONG_WEIGHT, "<p>Pesa 1 kg</p>")
    store.refresh("coat")

    listed = in_queue(decisions)
    assert listed is not None
    translation, warnings = listed
    assert translation == find(store.live, WRONG_WEIGHT)
    assert warnings == set()
    assert log.entries() == [entry]


@pytest.mark.parametrize("action", ["approve", "reject"])
def test_translation_rewritten_by_a_person_replaces_the_decision_without_a_new_review(
    catalogue: Catalogue, log: Log, action: str
) -> None:
    store = ChangingStore(catalogue)
    decisions = Decisions(store, log)
    decide(decisions, action)

    store.live = with_translation(catalogue, WRONG_WEIGHT, "<p>Pesa 1 kg</p>", Source.MANUAL)
    store.refresh("coat")

    assert find(decisions.catalogue(), WRONG_WEIGHT) == find(store.live, WRONG_WEIGHT)
    assert in_queue(decisions) is None


def test_changed_item_can_be_decided_again_and_undone(catalogue: Catalogue, log: Log) -> None:
    store = ChangingStore(catalogue)
    decisions = Decisions(store, log)
    first = approve(decisions, WRONG_WEIGHT)
    store.live = with_original(catalogue, WRONG_WEIGHT, "<p>Weighs 3 lb</p>")
    store.refresh("coat")

    second = approve(decisions, WRONG_WEIGHT)
    assert in_queue(decisions) is None

    undone = decisions.undo(second)
    listed = in_queue(decisions)
    assert listed is not None
    assert listed[0] == find(store.live, WRONG_WEIGHT)
    assert log.entries() == [first, second, undone]


def test_decision_counts_again_when_the_store_returns_to_what_was_decided(
    catalogue: Catalogue, log: Log
) -> None:
    store = ChangingStore(catalogue)
    decisions = Decisions(store, log)
    approve(decisions, WRONG_WEIGHT)
    store.live = with_original(catalogue, WRONG_WEIGHT, "<p>Weighs 3 lb</p>")
    store.refresh("coat")
    assert in_queue(decisions) is not None

    store.live = catalogue
    store.refresh("coat")

    assert in_queue(decisions) is None


@pytest.mark.parametrize("change", ["original", "translation"])
@pytest.mark.parametrize("action", ["approve", "reject"])
def test_undo_is_refused_when_the_store_changed_since_the_decision(
    catalogue: Catalogue, log: Log, action: str, change: str
) -> None:
    store = ChangingStore(catalogue)
    decisions = Decisions(store, log)
    entry = decide(decisions, action)
    change_store = with_original if change == "original" else with_translation
    store.live = change_store(catalogue, WRONG_WEIGHT, "<p>Weighs 3 lb</p>")

    with pytest.raises(UndoRefused):
        decisions.undo(entry)

    assert log.entries() == [entry]


def test_undo_of_an_undo_does_not_approve_a_changed_original(
    catalogue: Catalogue, log: Log
) -> None:
    store = ChangingStore(catalogue)
    decisions = Decisions(store, log)
    undone = decisions.undo(approve(decisions, WRONG_WEIGHT))
    store.live = with_original(catalogue, WRONG_WEIGHT, "<p>Weighs 3 lb</p>")

    with pytest.raises(UndoRefused):
        decisions.undo(undone)

    assert in_queue(decisions) is not None


def test_undo_of_a_reject_does_not_bring_back_a_translation_removed_from_the_store(
    catalogue: Catalogue, log: Log
) -> None:
    store = ChangingStore(catalogue)
    decisions = Decisions(store, log)
    rejected = decide(decisions, "reject")
    store.live = without_translation(catalogue, WRONG_WEIGHT)

    with pytest.raises(UndoRefused):
        decisions.undo(rejected)


def test_an_undone_decision_does_not_turn_a_reviewed_translation_into_an_automatic_one(
    catalogue: Catalogue, log: Log
) -> None:
    store = ChangingStore(catalogue)
    decisions = Decisions(store, log)
    decisions.undo(approve(decisions, WRONG_WEIGHT))
    store.live = with_translation(catalogue, WRONG_WEIGHT, AUTOMATIC.value, Source.MANUAL)
    store.refresh("coat")

    assert find(decisions.catalogue(), WRONG_WEIGHT) == find(store.live, WRONG_WEIGHT)
    assert in_queue(decisions) is None


def test_decision_without_a_known_original_stays_in_the_log_but_hides_nothing(
    decisions: Decisions, log: Log
) -> None:
    after = Version(AUTOMATIC.value, Source.MANUAL)
    entry = log.record_local(
        Change(WRONG_WEIGHT, Action.APPROVE, AUTOMATIC, after, original_digest=None)
    )

    assert in_queue(decisions) is not None
    assert log.entries() == [entry]
    with pytest.raises(UndoRefused):
        decisions.undo(entry)
