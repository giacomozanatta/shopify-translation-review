import sqlite3
import threading
from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum, auto

from translation_review.ai.check import AiResult, TextPair, check, check_many
from translation_review.ai.model import LanguageModel
from translation_review.ai.results import Results


class State(Enum):
    RUNNING = auto()
    STOPPING = auto()
    FINISHED = auto()
    STOPPED = auto()
    FAILED = auto()


@dataclass
class Run:
    total: int
    done: int = 0
    failed: int = 0
    state: State = State.RUNNING
    # Why the last check failed.
    error: str | None = None

    @property
    def is_active(self) -> bool:
        return self.state in (State.RUNNING, State.STOPPING)

    @property
    def left(self) -> int:
        return self.total - self.done


class Checker:
    """Checks texts when asked, one or many, and saves each result. One run at a time."""

    def __init__(self, model: LanguageModel, results: Results) -> None:
        self._model = model
        self.results = results
        self.run: Run | None = None
        self._thread: threading.Thread | None = None

    def is_current(self, result: AiResult | None) -> bool:
        return result is not None and result.is_current(self._model.name)

    def check(self, pair: TextPair) -> AiResult:
        result = check(pair, self._model)
        self.results.add(result)
        return result

    def start(self, pairs: Sequence[TextPair]) -> None:
        """Check in the background. Does nothing while a run is active."""
        if self.run is not None and self.run.is_active:
            return
        self.run = Run(len(pairs))
        self._thread = threading.Thread(target=self._work, args=(self.run, pairs), daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self.run is not None and self.run.state is State.RUNNING:
            self.run.state = State.STOPPING

    def wait(self) -> None:
        if self._thread is not None:
            self._thread.join()

    def _work(self, run: Run, pairs: Sequence[TextPair]) -> None:
        try:
            for _, result in check_many(pairs, self._model, lambda: run.state is State.STOPPING):
                self.results.add(result)
                run.done += 1
                if result.error is not None:
                    run.failed += 1
                    run.error = result.error
        except sqlite3.Error:
            run.error = "the results cannot be saved"
            run.state = State.FAILED
        else:
            if not run.left:
                run.state = State.FINISHED
            elif run.state is State.STOPPING:
                run.state = State.STOPPED
            else:
                run.state = State.FAILED
