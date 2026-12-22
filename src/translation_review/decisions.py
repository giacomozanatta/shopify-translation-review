from translation_review.catalogue import Catalogue, Source, Translation, TranslationKey
from translation_review.log import (
    Action,
    Change,
    LocalView,
    Log,
    LogEntry,
    Version,
    replay,
    version_of,
)
from translation_review.review import fingerprint
from translation_review.stores import TranslationStore


class TextChanged(Exception):
    """The original or the translation is no longer what the reviewer saw."""


class UndoRefused(Exception):
    pass


class Decisions:
    """Records what the reviewer decides, without writing to the store."""

    def __init__(self, store: TranslationStore, log: Log) -> None:
        self._store = store
        self.log = log

    def view(self) -> LocalView:
        return replay(self._store.catalogue(), self.log)

    def catalogue(self) -> Catalogue:
        return self.view().catalogue

    def translation(self, key: TranslationKey) -> Translation | None:
        return next((t for t in self.catalogue().translations if t.key == key), None)

    def approve(self, key: TranslationKey, seen: str) -> LogEntry:
        current = self.require_unchanged(key, seen)
        return self._record(current, Action.APPROVE, Version(current.value, Source.MANUAL))

    def edit(self, key: TranslationKey, seen: str, value: str) -> LogEntry:
        current = self.require_unchanged(key, seen)
        return self._record(current, Action.EDIT, Version(value, Source.MANUAL))

    def reject(self, key: TranslationKey, seen: str) -> LogEntry:
        return self._record(self.require_unchanged(key, seen), Action.REJECT, None)

    def undo(self, entry: LogEntry) -> LogEntry:
        change = entry.change
        self._store.refresh(change.key.product_id)
        if entry.id not in self.view().undoable:
            raise UndoRefused
        return self.log.record_local(
            Change(
                change.key,
                Action.UNDO,
                change.after,
                change.before,
                change.original_digest,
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

    def _record(self, current: Translation, action: Action, after: Version | None) -> LogEntry:
        return self.log.record_local(
            Change(current.key, action, version_of(current), after, current.text.digest)
        )
