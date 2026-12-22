import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path

from translation_review.catalogue import (
    Catalogue,
    Field,
    Locale,
    ProductText,
    Source,
    Translation,
    TranslationKey,
)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS log_entries (
    id INTEGER PRIMARY KEY,
    status TEXT NOT NULL CHECK (status IN ('LOCAL', 'STARTED', 'WRITTEN', 'FAILED')),
    outcome_of INTEGER UNIQUE REFERENCES log_entries (id),
    product_id TEXT NOT NULL,
    field TEXT NOT NULL,
    locale TEXT NOT NULL,
    action TEXT NOT NULL CHECK (action IN ('APPROVE', 'EDIT', 'REJECT', 'UNDO')),
    previous_value TEXT,
    new_value TEXT,
    source_before TEXT,
    source_after TEXT,
    undoes INTEGER REFERENCES log_entries (id),
    error TEXT,
    created_at TEXT NOT NULL,
    original_digest TEXT,
    CHECK ((outcome_of IS NOT NULL) = (status IN ('WRITTEN', 'FAILED'))),
    CHECK ((undoes IS NOT NULL) = (action = 'UNDO')),
    CHECK ((error IS NOT NULL) = (status = 'FAILED'))
);
CREATE TRIGGER IF NOT EXISTS log_entries_refuse_update BEFORE UPDATE ON log_entries
BEGIN SELECT RAISE(ABORT, 'log entries are never changed'); END;
CREATE TRIGGER IF NOT EXISTS log_entries_refuse_delete BEFORE DELETE ON log_entries
BEGIN SELECT RAISE(ABORT, 'log entries are never changed or deleted'); END;
"""


class Action(StrEnum):
    APPROVE = "APPROVE"
    EDIT = "EDIT"
    REJECT = "REJECT"
    UNDO = "UNDO"


class Status(StrEnum):
    """LOCAL decisions are never written to a store. A write has STARTED, then an outcome."""

    LOCAL = "LOCAL"
    STARTED = "STARTED"
    WRITTEN = "WRITTEN"
    FAILED = "FAILED"


@dataclass(frozen=True)
class Version:
    value: str
    source: Source


@dataclass(frozen=True)
class Change:
    """What a decision does to one translation. None stands for no translation.

    The digest identifies the original that the reviewer saw. Entries made before it was recorded
    have none.
    """

    key: TranslationKey
    action: Action
    before: Version | None
    after: Version | None
    original_digest: str | None
    undoes: int | None = None


@dataclass(frozen=True)
class LogEntry:
    id: int
    status: Status
    change: Change
    created_at: datetime
    outcome_of: int | None = None
    error: str | None = None


@dataclass(frozen=True)
class LocalView:
    """The catalogue as it would be if the local decisions that still count had been written."""

    catalogue: Catalogue
    undoable: frozenset[int]


def version_of(translation: Translation | None) -> Version | None:
    return None if translation is None else Version(translation.value, translation.source)


class Log:
    """Decisions in the order they were made, in a file that only ever grows."""

    def __init__(self, path: Path) -> None:
        self._path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.executescript(_SCHEMA)
            columns = [row["name"] for row in connection.execute("PRAGMA table_info(log_entries)")]
            # Files made by earlier versions lack this column.
            if "original_digest" not in columns:
                connection.execute("ALTER TABLE log_entries ADD COLUMN original_digest TEXT")

    def record_local(self, change: Change) -> LogEntry:
        return self._append(Status.LOCAL, change)

    def record_started(self, change: Change) -> LogEntry:
        return self._append(Status.STARTED, change)

    def record_written(self, started: LogEntry) -> LogEntry:
        return self._append(Status.WRITTEN, started.change, outcome_of=started.id)

    def record_failed(self, started: LogEntry, error: str) -> LogEntry:
        return self._append(Status.FAILED, started.change, outcome_of=started.id, error=error)

    def entries(self) -> list[LogEntry]:
        with self._connect() as connection:
            rows = connection.execute("SELECT * FROM log_entries ORDER BY id")
            return [_entry(row) for row in rows]

    def entry(self, entry_id: int) -> LogEntry | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM log_entries WHERE id = ?", (entry_id,)
            ).fetchone()
        return None if row is None else _entry(row)

    def unconfirmed(self) -> list[LogEntry]:
        """Writes that started and may or may not have reached the store."""
        entries = self.entries()
        confirmed = {entry.outcome_of for entry in entries}
        return [e for e in entries if e.status is Status.STARTED and e.id not in confirmed]

    def _append(
        self,
        status: Status,
        change: Change,
        outcome_of: int | None = None,
        error: str | None = None,
    ) -> LogEntry:
        created_at = datetime.now(UTC).replace(microsecond=0)
        with self._connect() as connection:
            [row] = connection.execute(
                """
                INSERT INTO log_entries (
                    status, outcome_of, product_id, field, locale, action, previous_value,
                    new_value, source_before, source_after, undoes, error, created_at,
                    original_digest
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                RETURNING *
                """,
                (
                    status,
                    outcome_of,
                    change.key.product_id,
                    change.key.field.value,
                    change.key.locale,
                    change.action,
                    change.before and change.before.value,
                    change.after and change.after.value,
                    change.before and change.before.source,
                    change.after and change.after.source,
                    change.undoes,
                    error,
                    created_at.isoformat(),
                    change.original_digest,
                ),
            )
        return _entry(row)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self._path)) as connection, connection:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            yield connection


def replay(catalogue: Catalogue, log: Log) -> LocalView:
    """Apply each local decision whose original and translation are still what the reviewer saw."""
    texts = {(text.product_id, text.field): text for text in catalogue.texts}
    translations = {translation.key: translation for translation in catalogue.translations}
    # What each decision that counts replaced, by the number of its entry.
    replaced: dict[int, Translation | None] = {}
    entries = log.entries()
    for entry in entries:
        change = entry.change
        text = texts.get((change.key.product_id, change.key.field))
        current = translations.get(change.key)
        # A product may have been deleted since the decision.
        if text is None or not _still_counts(entry, text, current):
            continue
        if change.undoes is not None and change.undoes not in replaced:
            continue
        replaced[entry.id] = current
        if change.undoes is not None:
            result = replaced[change.undoes]
        elif change.after is not None:
            # A decision is about the current original, so its translation is not outdated.
            after = change.after
            result = Translation(text, change.key.locale, after.value, after.source, outdated=False)
        else:
            result = None
        translations.pop(change.key, None)
        if result is not None:
            translations[change.key] = result
    undoable = frozenset(
        entry.id
        for entry in entries
        if entry.id in replaced
        and entry.change.after == version_of(translations.get(entry.change.key))
    )
    return LocalView(replace(catalogue, translations=tuple(translations.values())), undoable)


def _still_counts(entry: LogEntry, text: ProductText, current: Translation | None) -> bool:
    return (
        entry.status is Status.LOCAL
        and entry.change.original_digest == text.digest
        and entry.change.before == version_of(current)
    )


def _entry(row: sqlite3.Row) -> LogEntry:
    key = TranslationKey(row["product_id"], Field(row["field"]), Locale(row["locale"]))
    change = Change(
        key,
        Action(row["action"]),
        before=_version(row["previous_value"], row["source_before"]),
        after=_version(row["new_value"], row["source_after"]),
        original_digest=row["original_digest"],
        undoes=row["undoes"],
    )
    return LogEntry(
        row["id"],
        Status(row["status"]),
        change,
        datetime.fromisoformat(row["created_at"]),
        row["outcome_of"],
        row["error"],
    )


def _version(value: str | None, source: str | None) -> Version | None:
    if value is None or source is None:
        return None
    return Version(value, Source(source))
