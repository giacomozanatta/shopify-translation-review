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
    """What a decision does to one translation. None stands for no translation."""

    key: TranslationKey
    action: Action
    before: Version | None
    after: Version | None
    undoes: int | None = None


@dataclass(frozen=True)
class LogEntry:
    id: int
    status: Status
    change: Change
    created_at: datetime
    outcome_of: int | None = None
    error: str | None = None

    def can_be_undone(self, current: Translation | None) -> bool:
        return self.status is Status.LOCAL and self.change.after == version_of(current)


def version_of(translation: Translation | None) -> Version | None:
    return None if translation is None else Version(translation.value, translation.source)


class Log:
    """Decisions in the order they were made, in a file that only ever grows."""

    def __init__(self, path: Path) -> None:
        self._path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.executescript(_SCHEMA)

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
                    new_value, source_before, source_after, undoes, error, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                ),
            )
        return _entry(row)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self._path)) as connection, connection:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            yield connection


def replay(catalogue: Catalogue, log: Log) -> Catalogue:
    """The catalogue as it would be if the local decisions had been written."""
    texts = {(text.product_id, text.field): text for text in catalogue.texts}
    translations = {translation.key: translation for translation in catalogue.translations}
    outdated_before: dict[int, bool] = {}
    for entry in log.entries():
        change = entry.change
        text = texts.get((change.key.product_id, change.key.field))
        # A product may have been deleted since the decision.
        if entry.status is not Status.LOCAL or text is None:
            continue
        current = translations.pop(change.key, None)
        outdated_before[entry.id] = current is not None and current.outdated
        if change.after is not None:
            # A decision is about the current original; an undo returns to what was there before.
            outdated = change.undoes is not None and outdated_before.get(change.undoes, False)
            translations[change.key] = Translation(
                text, change.key.locale, change.after.value, change.after.source, outdated
            )
    return replace(catalogue, translations=tuple(translations.values()))


def _entry(row: sqlite3.Row) -> LogEntry:
    key = TranslationKey(row["product_id"], Field(row["field"]), Locale(row["locale"]))
    change = Change(
        key,
        Action(row["action"]),
        before=_version(row["previous_value"], row["source_before"]),
        after=_version(row["new_value"], row["source_after"]),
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
