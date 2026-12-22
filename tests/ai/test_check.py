import json
import threading
import time
from typing import Any

from fakes import FakeModel, answer, failing

from translation_review.ai.check import TextPair, check, check_many
from translation_review.ai.model import ModelError


def pairs(count: int) -> list[TextPair]:
    return [TextPair(f"text {number}", "testo", "en", "it") for number in range(count)]


def test_model_gets_readable_texts_and_their_languages() -> None:
    model = FakeModel()

    check(TextPair("<p>Dry &amp; warm</p>\n<ul><li>Soft</li></ul>", "<p>x</p>", "en", "it"), model)

    assert json.loads(model.asked[0]) == {
        "original_language": "en",
        "translation_language": "it",
        "original": "Dry & warm\nSoft",
        "translation": "x",
    }


def test_answer_in_another_format_is_a_failure() -> None:
    result = check(pairs(1)[0], FakeModel(lambda text: {"meaning": "fine"}))

    assert result.answer is None
    assert result.error is not None


def test_two_texts_are_checked_at_a_time() -> None:
    running, most, lock = 0, 0, threading.Lock()

    def reply(text: str) -> dict[str, Any]:
        nonlocal running, most
        with lock:
            running += 1
            most = max(most, running)
        time.sleep(0.02)
        with lock:
            running -= 1
        return answer()

    checked = list(check_many(pairs(6), FakeModel(reply)))

    assert {pair for pair, _ in checked} == set(pairs(6))
    assert most == 2


def test_no_new_check_starts_after_a_stop() -> None:
    model = FakeModel()
    done: list[TextPair] = []

    for pair, _ in check_many(pairs(10), model, should_stop=lambda: bool(done)):
        done.append(pair)

    assert len(model.asked) <= 3
    assert len(done) == len(model.asked)


def test_three_failures_in_a_row_end_the_run() -> None:
    model = FakeModel(failing)

    checked = list(check_many(pairs(10), model))

    assert len(checked) == len(model.asked) <= 4


def test_single_failures_do_not_end_the_run() -> None:
    def every_third_fails(text: str) -> dict[str, Any]:
        if "text 0" in text or "text 3" in text or "text 6" in text or "text 9" in text:
            raise ModelError("no answer within 60 seconds")
        return answer()

    assert len(list(check_many(pairs(10), FakeModel(every_third_fails)))) == 10
