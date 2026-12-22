from translation_review.catalogue import Catalogue, Source, Translation, TranslationKey
from translation_review.log import (
    Action,
    Change,
    DraftUse,
    Log,
    LogEntry,
    LogView,
    Status,
    Version,
    replay,
    version_of,
    written_view,
)
from translation_review.review import fingerprint
from translation_review.stores import StoreError, TranslationStore, WritableStore


class TextChanged(Exception):
    """The original or the translation is no longer what the reviewer saw."""


class UndoRefused(Exception):
    pass


class Decisions:
    """Records what the reviewer decides, without writing to the store."""

    # The entries that this kind of decision adds, and that it can undo.
    status = Status.LOCAL

    def __init__(self, store: TranslationStore, log: Log) -> None:
        self._store = store
        self.log = log

    def view(self) -> LogView:
        return replay(self._store.catalogue(), self.log)

    def catalogue(self) -> Catalogue:
        return self.view().catalogue

    def translation(self, key: TranslationKey) -> Translation | None:
        return next((t for t in self.catalogue().translations if t.key == key), None)

    def approve(self, key: TranslationKey, seen: str) -> LogEntry:
        current = self.require_unchanged(key, seen)
        return self._record(current, Action.APPROVE, Version(current.value, Source.MANUAL))

    def edit(
        self, key: TranslationKey, seen: str, value: str, draft: DraftUse | None = None
    ) -> LogEntry:
        current = self.require_unchanged(key, seen)
        return self._record(current, Action.EDIT, Version(value, Source.MANUAL), draft)

    def reject(self, key: TranslationKey, seen: str) -> LogEntry:
        return self._record(self.require_unchanged(key, seen), Action.REJECT, None)

    def undo(self, entry: LogEntry) -> LogEntry:
        change = entry.change
        self._store.refresh(change.key.product_id)
        if entry.id not in self.view().undoable:
            raise UndoRefused
        current = self.translation(change.key)
        return self._carry_out(
            Change(
                change.key,
                Action.UNDO,
                change.after,
                change.before,
                change.original_digest,
                was_outdated=current is not None and current.outdated,
                undoes=entry.id,
            )
        )

    def require_unchanged(self, key: TranslationKey, seen: str) -> Translation:
        """The current translation, if its fingerprint is still the one the reviewer saw."""
        self._store.refresh(key.product_id)
        current = self.translation(key)
        if current is None or fingerprint(current) != seen:
            raise TextChanged
        return current

    def _record(
        self,
        current: Translation,
        action: Action,
        after: Version | None,
        draft: DraftUse | None = None,
    ) -> LogEntry:
        return self._carry_out(
            Change(
                current.key,
                action,
                version_of(current),
                after,
                current.text.digest,
                current.outdated,
                draft=draft,
            )
        )

    def _carry_out(self, change: Change) -> LogEntry:
        return self.log.record_local(change)


class StoreDecisions(Decisions):
    """Writes what the reviewer decides to the store, and records it before and after."""

    status = Status.WRITTEN

    def __init__(self, store: WritableStore, log: Log) -> None:
        super().__init__(store, log)
        self._writable = store

    def view(self) -> LogView:
        return written_view(self._store.catalogue(), self.log)

    def _carry_out(self, change: Change) -> LogEntry:
        # If the program stops during the write, this entry shows that it may have been made.
        started = self.log.record_started(change)
        try:
            if change.after is None:
                self._writable.remove(change.key)
            else:
                self._writable.register(change.key, change.after)
        except StoreError as error:
            self.log.record_failed(started, str(error))
            raise
        return self.log.record_written(started)
