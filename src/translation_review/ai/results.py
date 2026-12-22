import json
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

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
    CHECK ((answer IS NULL) != (error IS NULL))
)
"""


class Results:
    """Every result of the model, in the file that also holds the decisions."""

    def __init__(self, path: Path) -> None:
        self._path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as connection, connection:
            connection.execute(_SCHEMA)

    def add(self, result: AiResult) -> None:
        with closing(sqlite3.connect(self._path)) as connection, connection:
            connection.execute(
                """
                INSERT INTO ai_results (
                    texts_digest, model, instructions_version, answer, error, seconds, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    result.texts_digest,
                    result.model,
                    result.version,
                    None if result.answer is None else json.dumps(result.answer),
                    result.error,
                    result.seconds,
                    result.created_at.isoformat(),
                ),
            )

    def latest(self) -> dict[str, AiResult]:
        """The newest answer for each pair of texts, or the newest failure if there is none."""
        with closing(sqlite3.connect(self._path)) as connection:
            rows = connection.execute(
                """
                SELECT texts_digest, model, instructions_version, answer, error, seconds, created_at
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
            )
            for digest, model, version, answer, error, seconds, created_at in rows
        }
