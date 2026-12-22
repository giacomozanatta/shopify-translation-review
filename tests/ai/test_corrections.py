import json
from typing import Any

from fakes import FakeModel, answer, fact

from translation_review.ai.corrections import correct_samples
from translation_review.catalogue import (
    Catalogue,
    Field,
    Locale,
    ProductText,
    Source,
    Translation,
)

TEXT = ProductText("coat", "Coat", 0, Field.DESCRIPTION, "Weighs 2.2 lb, dry flat", "digest")
WRONG = Translation(TEXT, Locale.IT, "Pesa 2,2 kg, asciugare", Source.AUTO_TRANSLATED, False)
CATALOGUE = Catalogue((TEXT,), (WRONG,), (), {WRONG.key: ("QUANTITY_MISMATCH",)})


def writer(text: str) -> FakeModel:
    return FakeModel(lambda _: {"text": text, "change": ""})


def test_error_is_gone_when_neither_the_rule_nor_the_check_warns() -> None:
    [good] = correct_samples(CATALOGUE, {}, writer("Pesa 1 kg, asciugare"), FakeModel())
    [bad] = correct_samples(CATALOGUE, {}, writer("Pesa 3 kg, asciugare"), FakeModel())

    assert (good.gone, good.new_high_warnings) == (1, 0)
    assert (bad.gone, bad.new_high_warnings) == (0, 1)
    assert good.kept_words == 0.75


def test_new_warning_of_a_kind_that_was_there_before_is_counted() -> None:
    def reply(text: str) -> dict[str, Any]:
        drying = fact("coat", "drying", "flat", "", "dry flat")
        found = json.loads(text)["translation"].split(", ")[1]
        return answer([drying], [drying | {"value": "hanging", "quote": found}])

    [correction] = correct_samples(CATALOGUE, {}, writer("Pesa 1 kg, asciugare"), FakeModel(reply))

    assert correction.gone == 0
    assert correction.new_high_warnings == 1
