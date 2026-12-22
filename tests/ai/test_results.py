import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from fakes import FakeModel, answer, failing

from translation_review.ai.check import TextPair, check
from translation_review.ai.instructions import VERSION
from translation_review.ai.results import Results, average_cost

PAIR = TextPair("Dry", "Asciutto", "en", "it")


def test_saved_result_is_found_by_its_texts(tmp_path: Path) -> None:
    results = Results(tmp_path / "log.sqlite3")
    result = check(PAIR, FakeModel())

    results.add(result)

    assert Results(tmp_path / "log.sqlite3").latest() == {PAIR.digest: result}
    assert result.answer == answer()
    assert (result.model, result.version, result.error) == ("fake-model", VERSION, None)
    assert result.is_current("fake-model")
    assert not result.is_current("another-model")


def test_texts_and_languages_all_count() -> None:
    others = [
        TextPair("Wet", "Asciutto", "en", "it"),
        TextPair("Dry", "Bagnato", "en", "it"),
        TextPair("Dry", "Asciutto", "de", "it"),
        TextPair("Dry", "Asciutto", "en", "nl"),
        TextPair("DryA", "sciutto", "en", "it"),
    ]

    assert len({pair.digest for pair in [PAIR, *others]}) == 6


def test_newest_answer_counts_and_a_failure_does_not_hide_it(tmp_path: Path) -> None:
    results = Results(tmp_path / "log.sqlite3")
    failure = check(PAIR, FakeModel(failing))
    results.add(failure)
    assert results.latest() == {PAIR.digest: failure}
    assert failure.error == "Claude Code is not signed in"
    assert not failure.is_current("fake-model")

    first, second = check(PAIR, FakeModel()), check(PAIR, FakeModel(lambda _: answer([])))
    for result in (first, second, failure):
        results.add(result)

    assert results.latest() == {PAIR.digest: second}


def test_file_made_before_the_cost_was_saved_still_works(tmp_path: Path) -> None:
    path = tmp_path / "log.sqlite3"
    Results(path).add(check(PAIR, FakeModel()))
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("ALTER TABLE ai_results DROP COLUMN cost")

    results = Results(path)
    [earlier] = results.latest().values()
    results.add(check(PAIR, FakeModel(cost=0.02)))

    assert earlier.cost is None
    assert results.latest()[PAIR.digest].cost == 0.02


def test_average_cost_leaves_out_unknown_ones() -> None:
    known = [check(PAIR, FakeModel(cost=cost)) for cost in (0.01, None, 0.03)]

    assert average_cost(known) == pytest.approx(0.02)
    assert average_cost([known[1]]) is None
