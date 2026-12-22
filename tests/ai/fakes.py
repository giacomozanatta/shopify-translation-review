from collections.abc import Callable
from typing import Any

from translation_review.ai.model import ModelError, Reply


def fact(part: str, subject: str, value: str, unit: str, quote: str) -> dict[str, str]:
    return {"part": part, "subject": subject, "value": value, "unit": unit, "quote": quote}


def answer(
    original: list[dict[str, str]] | None = None,
    translation: list[dict[str, str]] | None = None,
    meaning: str = "preserved",
    original_quotes: tuple[str, ...] = (),
    translation_quotes: tuple[str, ...] = (),
) -> dict[str, Any]:
    return {
        "original_facts": original or [],
        "translation_facts": translation or [],
        "meaning": meaning,
        "reason": "The care instruction is reversed",
        "original_quotes": list(original_quotes),
        "translation_quotes": list(translation_quotes),
    }


class FakeModel:
    """Answers from a function of the text it is given."""

    name = "fake-model"

    def __init__(
        self,
        reply: Callable[[str], dict[str, Any]] = lambda text: answer(),
        cost: float | None = None,
    ) -> None:
        self.reply = reply
        self.cost = cost
        self.asked: list[str] = []

    def answer(self, text: str) -> Reply:
        self.asked.append(text)
        return Reply(self.reply(text), self.cost)


def failing(text: str) -> dict[str, Any]:
    raise ModelError("Claude Code is not signed in")
