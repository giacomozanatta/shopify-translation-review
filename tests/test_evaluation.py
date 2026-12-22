from pathlib import Path

import pytest

from translation_review.catalogue import (
    Catalogue,
    Field,
    Locale,
    ProductText,
    Source,
    Translation,
)
from translation_review.evaluation import (
    Baseline,
    BaselineError,
    EvaluationResult,
    evaluate,
    read_baseline,
    report,
)


def catalogue(original: str, value: str, *labels: str) -> Catalogue:
    text = ProductText("coat", "Coat", 0, Field.DESCRIPTION, original, "digest")
    translation = Translation(text, Locale.IT, value, Source.AUTO_TRANSLATED, outdated=False)
    return Catalogue((text,), (translation,), (), {translation.key: labels})


def outcome_kinds(result: EvaluationResult) -> tuple[list[str], list[str], list[str]]:
    return (
        [outcome.kind for outcome in result.caught],
        [outcome.kind for outcome in result.missed],
        [outcome.kind for outcome in result.false_alarms],
    )


def test_label_with_a_matching_warning_is_caught() -> None:
    result = evaluate(catalogue("2 kg", "3 kg", "QUANTITY_MISMATCH"))

    assert outcome_kinds(result) == (["QUANTITY_MISMATCH"], [], [])


def test_label_without_a_warning_is_missed() -> None:
    result = evaluate(catalogue("2 kg", "Pesa 2 kg", "QUANTITY_MISMATCH"))

    assert outcome_kinds(result) == ([], ["QUANTITY_MISMATCH"], [])


@pytest.mark.parametrize("label", ["MATERIAL_SWAP", "MEANING"])
def test_errors_of_meaning_are_missed(label: str) -> None:
    result = evaluate(catalogue("Cotton shell, wool lining", "Esterno in lana", label))

    assert outcome_kinds(result) == ([], [label], [])


def test_warning_of_another_kind_is_a_false_alarm() -> None:
    result = evaluate(catalogue("2 kg", "3 kg", "SIZE_CHANGED"))

    assert outcome_kinds(result) == ([], ["SIZE_CHANGED"], ["QUANTITY_MISMATCH"])


def test_every_label_appears_exactly_once() -> None:
    labels = ("QUANTITY_MISMATCH", "SIZE_CHANGED", "MEANING")
    caught, missed, _ = outcome_kinds(evaluate(catalogue("2 kg, 5 g", "3 kg, 9 g", *labels)))

    assert sorted(caught + missed) == sorted(labels)


@pytest.mark.parametrize(
    ("baseline", "worse"),
    [
        (Baseline(caught=1, false_alarms=1), False),
        (Baseline(caught=0, false_alarms=2), False),
        (Baseline(caught=2, false_alarms=1), True),
        (Baseline(caught=1, false_alarms=0), True),
    ],
)
def test_result_is_worse_with_fewer_caught_or_more_false_alarms(
    baseline: Baseline, worse: bool
) -> None:
    result = evaluate(catalogue("2 kg, size M", "3 kg", "QUANTITY_MISMATCH"))

    assert result.is_worse_than(baseline) is worse


def test_report_names_each_outcome_and_the_totals() -> None:
    lines = report(evaluate(catalogue("2 kg", "3 kg", "QUANTITY_MISMATCH", "MEANING")))

    assert "Caught (1)\n  coat, description, it: QUANTITY_MISMATCH" in lines
    assert "Missed (1)\n  coat, description, it: MEANING" in lines
    assert "False alarms (0)" in lines


@pytest.mark.parametrize("content", ["not json", "[]", '{"caught": 1}', '{"caught": "a"}'])
def test_unusable_baseline_file_is_refused(tmp_path: Path, content: str) -> None:
    path = tmp_path / "baseline.json"
    path.write_text(content)

    with pytest.raises(BaselineError, match=r"baseline\.json"):
        read_baseline(path)
