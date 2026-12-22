import json
import sqlite3
from collections.abc import Iterable, Mapping
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Protocol

from translation_review.ai.check import AiResult

_SCHEMA = """
CREATE TABLE IF NOT EXISTS ai_results (
    id INTEGER PRIMARY KEY,
    texts_digest TEXT NOT NULL,
    model TEXT NOT NULL,
    instructions_version INTEGER NOT NULL,
    answer TEXT,
    error TEXT,
    seconds REAL NOT NULL,
    created_at TEXT NOT NULL,
    cost REAL,
    CHECK ((answer IS NULL) != (error IS NULL))
)
"""


class SavedResults(Protocol):
    def latest(self) -> Mapping[str, AiResult]: ...


class RecordedResults:
    """Results saved once in a file, for the demo."""

    def __init__(self, results: Iterable[AiResult]) -> None:
        self._by_digest = {result.texts_digest: result for result in results}

    def latest(self) -> Mapping[str, AiResult]:
        return self._by_digest


def average_cost(results: Iterable[AiResult]) -> float | None:
    known = [result.cost for result in results if result.cost is not None]
    return sum(known) / len(known) if known else None


class Results:
    """Every result of the model, in the file that also holds the decisions."""

    def __init__(self, path: Path) -> None:
        self._path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as connection, connection:
            connection.execute(_SCHEMA)
            # Files made by earlier versions lack this column.
            columns = {row[1] for row in connection.execute("PRAGMA table_info(ai_results)")}
            if "cost" not in columns:
                connection.execute("ALTER TABLE ai_results ADD COLUMN cost REAL")

    def add(self, result: AiResult) -> None:
        with closing(sqlite3.connect(self._path)) as connection, connection:
            connection.execute(
                """
                INSERT INTO ai_results (
                    texts_digest, model, instructions_version, answer, error, seconds,
                    created_at, cost
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    result.texts_digest,
                    result.model,
                    result.version,
                    None if result.answer is None else json.dumps(result.answer),
                    result.error,
                    result.seconds,
                    result.created_at.isoformat(),
                    result.cost,
                ),
            )

    def latest(self) -> dict[str, AiResult]:
        """The newest answer for each pair of texts, or the newest failure if there is none."""
        with closing(sqlite3.connect(self._path)) as connection:
            rows = connection.execute(
                """
                SELECT texts_digest, model, instructions_version, answer, error, seconds,
                    created_at, cost
                FROM ai_results ORDER BY answer IS NOT NULL, id
                """
            ).fetchall()
        return {
            digest: AiResult(
                digest,
                model,
                version,
                None if answer is None else json.loads(answer),
                error,
                seconds,
                datetime.fromisoformat(created_at),
                cost,
            )
            for digest, model, version, answer, error, seconds, created_at, cost in rows
        }
