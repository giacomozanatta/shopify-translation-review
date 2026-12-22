import sqlite3
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from conftest import WRONG_WEIGHT
from translation_review.catalogue import Source
from translation_review.log import Action, Change, DraftUse, Log, Status, Version

EDIT = Change(
    WRONG_WEIGHT,
    Action.EDIT,
    before=Version("Pesa 2,2 kg", Source.AUTO_TRANSLATED),
    after=Version("Pesa 1 kg", Source.MANUAL),
    original_digest="digest of the original",
    was_outdated=True,
)
REJECT = replace(EDIT, action=Action.REJECT, before=EDIT.after, after=None)

# The table as it was before the log recorded which original a decision was about.
FIRST_SCHEMA = """
CREATE TABLE log_entries (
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
CREATE TRIGGER log_entries_refuse_update BEFORE UPDATE ON log_entries
BEGIN SELECT RAISE(ABORT, 'log entries are never changed'); END;
CREATE TRIGGER log_entries_refuse_delete BEFORE DELETE ON log_entries
BEGIN SELECT RAISE(ABORT, 'log entries are never changed or deleted'); END;
INSERT INTO log_entries VALUES (
    1, 'LOCAL', NULL, 'coat', 'body_html', 'it', 'EDIT', 'Pesa 2,2 kg', 'Pesa 1 kg',
    'AUTO_TRANSLATED', 'MANUAL', NULL, NULL, '2026-12-22T10:00:00+00:00'
);
"""


@pytest.mark.parametrize(
    "statement", ["UPDATE log_entries SET new_value = 'x'", "DELETE FROM log_entries"]
)
def test_database_refuses_to_change_or_delete_entries(tmp_path: Path, statement: str) -> None:
    path = tmp_path / "log.sqlite3"
    log = Log(path)
    entry = log.record_local(EDIT)

    with (
        closing(sqlite3.connect(path)) as connection,
        pytest.raises(sqlite3.IntegrityError, match="never changed"),
    ):
        connection.execute(statement)

    assert log.entries() == [entry]


def test_local_entry_is_stored_with_every_detail(tmp_path: Path) -> None:
    path = tmp_path / "log.sqlite3"
    before = datetime.now(UTC).replace(microsecond=0)
    Log(path).record_local(EDIT)

    with closing(sqlite3.connect(path)) as connection:
        connection.row_factory = sqlite3.Row
        [row] = [dict(row) for row in connection.execute("SELECT * FROM log_entries")]
    created_at = datetime.fromisoformat(row.pop("created_at"))
    assert before <= created_at <= datetime.now(UTC)
    assert row == {
        "id": 1,
        "status": "LOCAL",
        "outcome_of": None,
        "product_id": "coat",
        "field": "body_html",
        "locale": "it",
        "action": "EDIT",
        "previous_value": "Pesa 2,2 kg",
        "new_value": "Pesa 1 kg",
        "source_before": "AUTO_TRANSLATED",
        "source_after": "MANUAL",
        "original_digest": "digest of the original",
        "was_outdated": 1,
        "draft": None,
        "undoes": None,
        "error": None,
    }


def test_entries_survive_reopening_the_file(tmp_path: Path) -> None:
    path = tmp_path / "new-folder" / "log.sqlite3"
    first = Log(path)
    recorded = [first.record_local(EDIT), first.record_local(REJECT)]

    assert Log(path).entries() == recorded
    assert recorded[1].change == REJECT


def test_file_from_an_earlier_version_keeps_its_entries_and_accepts_new_ones(
    tmp_path: Path,
) -> None:
    path = tmp_path / "log.sqlite3"
    with closing(sqlite3.connect(path)) as connection:
        connection.executescript(FIRST_SCHEMA)

    log = Log(path)
    [earlier] = log.entries()
    assert earlier.change == replace(EDIT, original_digest=None, was_outdated=False)
    added = log.record_local(EDIT)

    assert Log(path).entries() == [earlier, added]
    assert added.change == EDIT
    with (
        closing(sqlite3.connect(path)) as connection,
        pytest.raises(sqlite3.IntegrityError, match="never changed"),
    ):
        connection.execute("UPDATE log_entries SET original_digest = 'x'")


def test_entry_is_found_by_its_number(log: Log) -> None:
    log.record_local(EDIT)
    second = log.record_local(REJECT)

    assert log.entry(second.id) == second
    assert log.entry(99) is None


def test_started_write_is_unconfirmed_until_it_has_an_outcome(log: Log) -> None:
    log.record_local(EDIT)
    first, second = log.record_started(EDIT), log.record_started(REJECT)
    assert log.unconfirmed() == [first, second]

    written = log.record_written(first)
    assert log.unconfirmed() == [second]

    failed = log.record_failed(second, "store unavailable")
    assert log.unconfirmed() == []

    assert (written.status, written.outcome_of, written.change) == (Status.WRITTEN, first.id, EDIT)
    assert (failed.status, failed.outcome_of, failed.error) == (
        Status.FAILED,
        second.id,
        "store unavailable",
    )


def test_a_started_write_has_only_one_outcome(log: Log) -> None:
    started = log.record_started(EDIT)
    log.record_written(started)

    with pytest.raises(sqlite3.IntegrityError):
        log.record_failed(started, "too late")


def test_use_of_a_draft_is_kept_with_the_decision_and_its_outcome(tmp_path: Path) -> None:
    log = Log(tmp_path / "log.sqlite3")
    started = log.record_started(replace(EDIT, draft=DraftUse.CHANGED))
    log.record_written(started)
    log.record_local(EDIT)

    assert [entry.change.draft for entry in log.entries()] == [
        DraftUse.CHANGED,
        DraftUse.CHANGED,
        None,
    ]
