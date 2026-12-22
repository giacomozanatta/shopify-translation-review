import json
import sqlite3
import time
from collections.abc import Iterable, Sequence
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from translation_review.ai.check import TextPair
from translation_review.ai.instructions import FIX_VERSION
from translation_review.ai.model import LanguageModel, ModelError
from translation_review.ai.run import Checker
from translation_review.review import ReviewItem, texts_of

_SCHEMA = """
CREATE TABLE IF NOT EXISTS ai_drafts (
    id INTEGER PRIMARY KEY,
    texts_digest TEXT NOT NULL,
    model TEXT NOT NULL,
    instructions_version INTEGER NOT NULL,
    text TEXT,
    change TEXT,
    error TEXT,
    seconds REAL NOT NULL,
    cost REAL,
    created_at TEXT NOT NULL,
    dismissed INTEGER NOT NULL DEFAULT 0,
    CHECK ((text IS NULL) != (error IS NULL))
)
"""
_COLUMNS = (
    "texts_digest, model, instructions_version, text, change, error, seconds, cost, created_at"
)


@dataclass(frozen=True)
class Draft:
    """A new text for one original and its current translation, or why there is none."""

    texts_digest: str
    model: str
    version: int
    text: str | None
    change: str | None
    error: str | None
    seconds: float
    cost: float | None
    created_at: datetime
    # The number of its row, once it is saved.
    id: int | None = None


class Drafts:
    """Every draft, in the file that also holds the decisions."""

    def __init__(self, path: Path) -> None:
        self._path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as connection, connection:
            connection.execute(_SCHEMA)

    def add(self, draft: Draft, dismissed: bool = False) -> None:
        with closing(sqlite3.connect(self._path)) as connection, connection:
            connection.execute(
                f"INSERT INTO ai_drafts ({_COLUMNS}, dismissed) "  # noqa: S608
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    draft.texts_digest,
                    draft.model,
                    draft.version,
                    draft.text,
                    draft.change,
                    draft.error,
                    draft.seconds,
                    draft.cost,
                    draft.created_at.isoformat(),
                    dismissed,
                ),
            )

    def dismiss(self, draft: Draft) -> None:
        """Stop offering a draft that was approved or discarded."""
        self.add(draft, dismissed=True)

    def add_new(self, drafts: Iterable[Draft]) -> None:
        """Add the drafts for texts that never had one."""
        with closing(sqlite3.connect(self._path)) as connection:
            known = {row[0] for row in connection.execute("SELECT texts_digest FROM ai_drafts")}
        for draft in drafts:
            if draft.texts_digest not in known:
                self.add(draft)

    def latest(self) -> dict[str, Draft]:
        """The newest draft for each pair of texts, unless it was approved or discarded."""
        with closing(sqlite3.connect(self._path)) as connection:
            rows = connection.execute(
                f"SELECT {_COLUMNS}, id, dismissed FROM ai_drafts ORDER BY id"  # noqa: S608
            ).fetchall()
        newest = {row[0]: row for row in rows}
        return {digest: _draft(row) for digest, row in newest.items() if not row[-1]}


def _draft(row: tuple[Any, ...]) -> Draft:
    digest, model, version, text, change, error, seconds, cost, created_at, number, _ = row
    date = datetime.fromisoformat(created_at)
    return Draft(digest, model, version, text, change, error, seconds, cost, date, number)


class Drafter:
    """Asks the model for a correction, and then for a check of what it wrote."""

    def __init__(self, model: LanguageModel, drafts: Drafts, checker: Checker) -> None:
        self._model = model
        self._drafts = drafts
        self._checker = checker

    def fix(self, item: ReviewItem, protected_names: Sequence[str]) -> None:
        texts = texts_of(item.translation)
        draft = write_correction(
            texts, [warning.reason for warning in item.warnings], protected_names, self._model
        )
        self._drafts.add(draft)
        if draft.text is not None and draft.text != texts.translation:
            self._checker.check(with_text(texts, draft.text))


def with_text(texts: TextPair, translation: str) -> TextPair:
    return TextPair(
        texts.original, translation, texts.original_language, texts.translation_language
    )


def write_correction(
    texts: TextPair, problems: Sequence[str], protected_names: Sequence[str], model: LanguageModel
) -> Draft:
    started = time.monotonic()
    text: str | None = None
    change: str | None = None
    error: str | None = None
    cost: float | None = None
    try:
        reply = model.answer(
            json.dumps(
                {
                    "original_language": texts.original_language,
                    "translation_language": texts.translation_language,
                    "original": texts.original,
                    "translation": texts.translation,
                    "problems": list(problems),
                    "names_to_keep": list(protected_names),
                },
                ensure_ascii=False,
            )
        )
        cost = reply.cost
        match reply.content:
            case {"text": str(written), "change": str(summary)} if written.strip():
                text, change = written, summary
            case _:
                raise ModelError("no text in the answer")
    except ModelError as problem:
        error = str(problem)
    return Draft(
        texts.digest,
        model.name,
        FIX_VERSION,
        text,
        change,
        error,
        round(time.monotonic() - started, 1),
        cost,
        datetime.now(UTC).replace(microsecond=0),
    )
