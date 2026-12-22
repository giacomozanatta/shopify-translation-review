import threading
from pathlib import Path
from typing import Any

import pytest
from fakes import FakeModel, answer, failing

from translation_review.ai.check import TextPair
from translation_review.ai.results import Results
from translation_review.ai.run import Checker, State


def pairs(count: int) -> list[TextPair]:
    return [TextPair(f"text {number}", "testo", "en", "it") for number in range(count)]


@pytest.fixture
def results(tmp_path: Path) -> Results:
    return Results(tmp_path / "log.sqlite3")


def test_run_saves_every_result_and_counts_them(results: Results) -> None:
    checker = Checker(FakeModel(), results)

    checker.start(pairs(5))
    checker.wait()

    assert checker.run is not None
    assert (checker.run.state, checker.run.total, checker.run.done) == (State.FINISHED, 5, 5)
    assert len(results.latest()) == 5


def test_stopped_run_keeps_its_results_and_starts_no_more_checks(results: Results) -> None:
    started, go_on = threading.Event(), threading.Event()

    def reply(text: str) -> dict[str, Any]:
        started.set()
        go_on.wait(5)
        return answer()

    model = FakeModel(reply)
    checker = Checker(model, results)
    checker.start(pairs(10))
    started.wait(5)

    checker.stop()
    run = checker.run
    assert run is not None
    seen = [run.state]
    go_on.set()
    checker.wait()

    assert [*seen, run.state] == [State.STOPPING, State.STOPPED]
    assert run.done == len(model.asked) == len(results.latest()) <= 2
    assert run.left == 10 - run.done


def test_second_run_does_not_start_while_one_is_running(results: Results) -> None:
    go_on = threading.Event()

    def reply(text: str) -> dict[str, Any]:
        go_on.wait(5)
        return answer()

    checker = Checker(FakeModel(reply), results)
    checker.start(pairs(2))
    checker.start(pairs(9))
    go_on.set()
    checker.wait()

    assert checker.run is not None
    assert checker.run.total == 2


def test_run_that_keeps_failing_ends_with_the_reason(results: Results) -> None:
    checker = Checker(FakeModel(failing), results)

    checker.start(pairs(10))
    checker.wait()

    assert checker.run is not None
    assert checker.run.state is State.FAILED
    assert checker.run.error == "Claude Code is not signed in"
    assert checker.run.failed == checker.run.done < 10


def test_run_ends_when_results_cannot_be_saved(tmp_path: Path) -> None:
    results = Results(tmp_path / "log.sqlite3")
    checker = Checker(FakeModel(), results)
    (tmp_path / "log.sqlite3").write_bytes(b"not a database")

    checker.start(pairs(4))
    checker.wait()

    assert checker.run is not None
    assert checker.run.state is State.FAILED
    assert checker.run.error == "the results cannot be saved"
