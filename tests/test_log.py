import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import pytest

from conftest import WRONG_WEIGHT
from translation_review.catalogue import Source
from translation_review.log import Action, Change, Log, Status, Version

EDIT = Change(
    WRONG_WEIGHT,
    Action.EDIT,
    before=Version("Pesa 2,2 kg", Source.AUTO_TRANSLATED),
    after=Version("Pesa 1 kg", Source.MANUAL),
)
REJECT = Change(WRONG_WEIGHT, Action.REJECT, before=EDIT.after, after=None)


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
        "undoes": None,
        "error": None,
    }


def test_entries_survive_reopening_the_file(tmp_path: Path) -> None:
    path = tmp_path / "new-folder" / "log.sqlite3"
    first = Log(path)
    recorded = [first.record_local(EDIT), first.record_local(REJECT)]

    assert Log(path).entries() == recorded
    assert recorded[1].change == REJECT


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
