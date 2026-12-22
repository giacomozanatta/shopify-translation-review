import json
import time
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from hashlib import sha256
from typing import Any

from translation_review.ai.findings import findings
from translation_review.ai.instructions import VERSION
from translation_review.ai.model import LanguageModel, ModelError
from translation_review.checks.tags import visible_text

# Each check starts a program of its own, which uses a lot of memory.
_AT_A_TIME = 2
# A missing sign-in or a used-up limit makes every check fail.
_FAILURES_THAT_END_A_RUN = 3


@dataclass(frozen=True)
class TextPair:
    original: str
    translation: str
    original_language: str
    translation_language: str

    @property
    def digest(self) -> str:
        return sha256(json.dumps(asdict(self), sort_keys=True).encode()).hexdigest()


@dataclass(frozen=True)
class AiResult:
    """The model's answer about two texts, or the error that prevented it."""

    texts_digest: str
    model: str
    version: int
    answer: dict[str, Any] | None
    error: str | None
    seconds: float
    created_at: datetime
    # Estimated by the command, in dollars. Unknown for results saved before it was recorded.
    cost: float | None = None

    def is_current(self, model: str) -> bool:
        return self.answer is not None and (self.model, self.version) == (model, VERSION)


def check(pair: TextPair, model: LanguageModel) -> AiResult:
    started = time.monotonic()
    answer, error, cost = None, None, None
    try:
        reply = model.answer(_readable(pair))
        answer, cost = reply.content, reply.cost
        # An answer that cannot be used is a failure now, not when it is shown.
        findings(answer, pair.original, pair.translation)
    except ModelError as problem:
        answer, error = None, str(problem)
    return AiResult(
        pair.digest,
        model.name,
        VERSION,
        answer,
        error,
        round(time.monotonic() - started, 1),
        datetime.now(UTC).replace(microsecond=0),
        cost,
    )


def check_many(
    pairs: Iterable[TextPair],
    model: LanguageModel,
    should_stop: Callable[[], bool] = lambda: False,
) -> Iterator[tuple[TextPair, AiResult]]:
    """Give each result as it is ready. Checks that have started are finished after a stop."""
    waiting = iter(pairs)
    failures = 0
    with ThreadPoolExecutor(_AT_A_TIME) as pool:
        running: dict[Future[AiResult], TextPair] = {}
        while True:
            while (
                len(running) < _AT_A_TIME
                and failures < _FAILURES_THAT_END_A_RUN
                and not should_stop()
                and (pair := next(waiting, None))
            ):
                running[pool.submit(check, pair, model)] = pair
            if not running:
                return
            for future in wait(running, return_when=FIRST_COMPLETED).done:
                result = future.result()
                failures = failures + 1 if result.error else 0
                yield running.pop(future), result


def _readable(pair: TextPair) -> str:
    return json.dumps(
        asdict(pair) | {"original": _lines(pair.original), "translation": _lines(pair.translation)},
        ensure_ascii=False,
    )


def _lines(text: str) -> str:
    lines = (line.strip() for line in visible_text(text).text.splitlines())
    return "\n".join(line for line in lines if line)
