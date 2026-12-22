from dataclasses import replace

import pytest

from conftest import NO_WARNINGS, OUTDATED, WRONG_WEIGHT, EditableStore, find
from translation_review.catalogue import Catalogue, Source, Translation, TranslationKey
from translation_review.decisions import Decisions, StoreDecisions, TextChanged, UndoRefused
from translation_review.log import Action, Change, Log, LogEntry, Status, Version
from translation_review.review import fingerprint, queue
from translation_review.stores import SampleStore, StoreError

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
        Change(
            WRONG_WEIGHT, Action.APPROVE, AUTOMATIC, after, original_digest=None, was_outdated=False
        )
    )

    assert in_queue(decisions) is not None
    assert log.entries() == [entry]
    with pytest.raises(UndoRefused):
        decisions.undo(entry)


def test_undone_approval_of_an_outdated_reviewed_translation_offers_undo_only_once(
    catalogue: Catalogue, log: Log
) -> None:
    reviewed = with_translation(catalogue, OUTDATED, "<p>Asciutti</p>", Source.MANUAL)
    decisions = Decisions(SampleStore(reviewed), log)
    approved = approve(decisions, OUTDATED)
    assert OUTDATED not in {item.translation.key for item in queue(decisions.catalogue())}

    undone = decisions.undo(approved)

    assert find(decisions.catalogue(), OUTDATED) == find(reviewed, OUTDATED)
    assert decisions.view().undoable == {undone.id}


@pytest.mark.parametrize(
    ("action", "written"),
    [
        ("approve", Version(AUTOMATIC.value, Source.MANUAL)),
        ("edit", Version("<p>Pesa 1 kg</p>", Source.MANUAL)),
        ("reject", None),
    ],
)
def test_written_decision_changes_the_store_and_is_logged_before_and_after(
    writing: StoreDecisions,
    editable: EditableStore,
    log: Log,
    action: str,
    written: Version | None,
) -> None:
    seen_during_write: list[LogEntry] = []
    editable.on_write = lambda: seen_during_write.extend(log.entries())

    entry = decide(writing, action)

    assert editable.writes == [(WRONG_WEIGHT, written)]
    [started] = seen_during_write
    assert started.status is Status.STARTED
    assert (entry.status, entry.outcome_of) == (Status.WRITTEN, started.id)
    assert started.change == entry.change
    assert (entry.change.before, entry.change.after) == (AUTOMATIC, written)
    assert log.entries() == [started, entry]
    assert in_queue(writing) is None


def test_refused_write_is_logged_as_failed_and_leaves_the_item_in_the_queue(
    writing: StoreDecisions, editable: EditableStore, log: Log
) -> None:
    def refuse() -> None:
        raise StoreError("translationsRegister: value: Refused by the store")

    editable.on_write = refuse

    with pytest.raises(StoreError, match="Refused by the store"):
        approve(writing, WRONG_WEIGHT)

    started, failed = log.entries()
    assert (failed.status, failed.outcome_of) == (Status.FAILED, started.id)
    assert failed.error == "translationsRegister: value: Refused by the store"
    assert log.unconfirmed() == []
    assert in_queue(writing) is not None
    with pytest.raises(UndoRefused):
        writing.undo(failed)


def test_write_interrupted_before_its_outcome_stays_unconfirmed_and_cannot_be_undone(
    writing: StoreDecisions, editable: EditableStore, log: Log
) -> None:
    def interrupt() -> None:
        # The write reached the store, but the program stops before it knows.
        editable.live = with_translation(
            editable.live, WRONG_WEIGHT, AUTOMATIC.value, Source.MANUAL
        )
        raise KeyboardInterrupt

    editable.on_write = interrupt
    with pytest.raises(KeyboardInterrupt):
        approve(writing, WRONG_WEIGHT)

    editable.on_write = lambda: None
    restarted = StoreDecisions(editable, log)
    [started] = log.unconfirmed()
    assert log.entries() == [started]
    with pytest.raises(UndoRefused):
        restarted.undo(started)


@pytest.mark.parametrize("action", ["approve", "edit", "reject"])
def test_undo_writes_the_previous_text_and_source_to_the_store(
    writing: StoreDecisions, editable: EditableStore, action: str
) -> None:
    before = find(editable.live, WRONG_WEIGHT)
    entry = decide(writing, action)

    undone = writing.undo(entry)

    assert (undone.status, undone.change.undoes) == (Status.WRITTEN, entry.id)
    assert editable.writes[-1] == (WRONG_WEIGHT, AUTOMATIC)
    assert find(editable.live, WRONG_WEIGHT) == before
    assert in_queue(writing) is not None

    writing.undo(undone)
    assert editable.writes[-1] == (WRONG_WEIGHT, entry.change.after)


@pytest.mark.parametrize("change", ["original", "translation", "source"])
def test_written_decision_or_undo_is_refused_when_the_store_changed(
    writing: StoreDecisions, editable: EditableStore, log: Log, change: str
) -> None:
    entry = decide(writing, "edit")
    seen = shown(writing, WRONG_WEIGHT)
    if change == "original":
        editable.live = with_original(editable.live, WRONG_WEIGHT, "<p>Weighs 3 lb</p>")
    elif change == "translation":
        editable.live = with_translation(
            editable.live, WRONG_WEIGHT, "<p>Pesa 3 kg</p>", Source.MANUAL
        )
    else:
        editable.live = with_translation(editable.live, WRONG_WEIGHT, "<p>Pesa 1 kg</p>")
    entries, writes = log.entries(), list(editable.writes)

    with pytest.raises(TextChanged):
        writing.approve(WRONG_WEIGHT, seen)
    with pytest.raises(UndoRefused):
        writing.undo(entry)

    assert (log.entries(), editable.writes) == (entries, writes)


@pytest.mark.parametrize("action", ["approve", "reject"])
def test_dry_run_decisions_hide_nothing_and_cannot_be_undone_when_writing(
    editable: EditableStore, log: Log, action: str
) -> None:
    dry_run = Decisions(editable, log)
    entry = decide(dry_run, action)
    assert in_queue(dry_run) is None

    writing = StoreDecisions(editable, log)

    assert in_queue(writing) is not None
    assert writing.catalogue() == editable.live
    with pytest.raises(UndoRefused):
        writing.undo(entry)
    assert editable.writes == []


def test_dry_run_cannot_undo_a_written_decision(
    writing: StoreDecisions, editable: EditableStore, log: Log
) -> None:
    entry = decide(writing, "approve")

    with pytest.raises(UndoRefused):
        Decisions(editable, log).undo(entry)


@pytest.mark.parametrize("source", list(Source))
@pytest.mark.parametrize("action", ["approve", "reject"])
def test_undo_keeps_an_outdated_translation_in_the_queue_until_it_is_decided_again(
    catalogue: Catalogue, log: Log, action: str, source: Source
) -> None:
    editable = EditableStore(with_translation(catalogue, OUTDATED, "<p>Asciutti</p>", source))
    writing = StoreDecisions(editable, log)
    before = find(writing.catalogue(), OUTDATED)
    decide_outdated = writing.approve if action == "approve" else writing.reject

    writing.undo(decide_outdated(OUTDATED, shown(writing, OUTDATED)))

    for mode in (writing, StoreDecisions(editable, log), Decisions(editable, log)):
        assert find(mode.catalogue(), OUTDATED) == before
        assert OUTDATED in {item.translation.key for item in queue(mode.catalogue())}

    approve(writing, OUTDATED)
    assert OUTDATED not in {item.translation.key for item in queue(writing.catalogue())}


def test_mark_kept_by_an_undo_ends_when_the_translation_changes_in_the_store(
    catalogue: Catalogue, log: Log
) -> None:
    editable = EditableStore(catalogue)
    writing = StoreDecisions(editable, log)
    writing.undo(approve(writing, OUTDATED))

    editable.live = with_translation(editable.live, OUTDATED, "<p>Asciutti e caldi</p>")
    editable.refresh("boots")

    current = find(writing.catalogue(), OUTDATED)
    assert current is not None
    assert not current.outdated
