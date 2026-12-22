import pytest
from fakes import answer, fact

from translation_review.ai.findings import findings
from translation_review.ai.model import ModelError
from translation_review.checks.warnings import Severity, WarningKind

ORIGINAL = "<p><b>Cotton</b> shell, wool lining. Weighs 2.2 lb.</p>"
TRANSLATION = "<p>Esterno in <b>lana</b>, fodera in cotone. Pesa 1 kg.</p>"


def shell(value: str, quote: str) -> dict[str, str]:
    return fact("shell", "material", value, "", quote)


def weight(value: str, unit: str, quote: str) -> dict[str, str]:
    return fact("jacket", "weight", value, unit, quote)


def test_a_different_fact_is_a_high_warning_with_both_quotes_marked() -> None:
    result = answer([shell("cotton", "Cotton shell")], [shell("wool", "Esterno in lana")])

    [warning] = findings(result, ORIGINAL, TRANSLATION)

    assert warning.kind is WarningKind.AI_FACT
    assert warning.kind.severity is Severity.HIGH
    assert warning.reason == (
        'AI check: shell, material: "cotton" in the original, "wool" in the translation'
    )
    [original], [translation] = warning.original_spans, warning.translation_spans
    assert ORIGINAL[original.start : original.end] == "Cotton</b> shell"
    assert TRANSLATION[translation.start : translation.end] == "Esterno in <b>lana"


def test_the_same_fact_gives_nothing() -> None:
    result = answer([shell("Cotton", "Cotton shell")], [shell("cotton", "Esterno in lana")])

    assert findings(result, ORIGINAL, TRANSLATION) == []


@pytest.mark.parametrize(
    ("value", "unit", "differs"),
    [
        ("1", "kg", False),
        ("1.0", "KG", False),
        ("1000", "g", False),
        ("2.2", "kg", True),
        ("1", "cm", True),
        ("one", "kg", True),
        ("NaN", "kg", True),
    ],
)
def test_amounts_are_compared_with_the_tolerances_of_the_quantity_check(
    value: str, unit: str, differs: bool
) -> None:
    result = answer([weight("2.2", "lb", "2.2 lb")], [weight(value, unit, "1 kg")])

    assert bool(findings(result, ORIGINAL, TRANSLATION)) is differs


def test_a_count_is_compared_by_its_number_when_its_unit_is_only_a_word() -> None:
    two = fact("jacket", "buttons", "2", "buttons", "shell")

    assert findings(answer([two], [two | {"unit": "", "quote": "fodera"}]), "shell", "fodera") == []
    assert findings(answer([two], [two | {"value": "1", "quote": "fodera"}]), "shell", "fodera")


def test_one_equal_value_is_enough_when_a_fact_is_repeated() -> None:
    original = [shell("cotton", "Cotton shell"), shell("wool", "wool lining")]

    result = answer(original, [shell("wool", "Esterno in lana")])

    assert findings(result, ORIGINAL, TRANSLATION) == []


def test_a_fact_on_one_side_only_gives_nothing() -> None:
    result = answer([shell("cotton", "Cotton shell")], [])

    assert findings(result, ORIGINAL, TRANSLATION) == []


@pytest.mark.parametrize(
    ("original", "translation"),
    [("Silk shell", "Esterno in lana"), ("Cotton shell", "Esterno in seta"), ("", "Esterno")],
)
def test_a_finding_is_dropped_when_a_quote_is_not_in_the_text(
    original: str, translation: str
) -> None:
    facts = answer([shell("cotton", original)], [shell("wool", translation)])
    verdict = answer(
        meaning="not_preserved", original_quotes=(original,), translation_quotes=(translation,)
    )

    assert findings(facts, ORIGINAL, TRANSLATION) == []
    assert findings(verdict, ORIGINAL, TRANSLATION) == []


@pytest.mark.parametrize(
    ("meaning", "kind", "severity"),
    [
        ("not_preserved", WarningKind.AI_MEANING, Severity.MEDIUM),
        ("unsure", WarningKind.AI_UNSURE, Severity.LOW),
    ],
)
def test_the_verdict_is_a_warning_with_its_reason(
    meaning: str, kind: WarningKind, severity: Severity
) -> None:
    result = answer(meaning=meaning, original_quotes=("wool\nlining",))

    [warning] = findings(result, ORIGINAL, TRANSLATION)

    assert (warning.kind, warning.kind.severity) == (kind, severity)
    assert warning.reason == "AI check: The care instruction is reversed"
    assert [span.text for span in warning.original_spans] == ["wool lining"]


def test_a_verdict_without_a_quote_is_dropped() -> None:
    assert findings(answer(meaning="not_preserved"), ORIGINAL, TRANSLATION) == []


def test_preserved_meaning_gives_nothing() -> None:
    assert findings(answer(original_quotes=("wool lining",)), ORIGINAL, TRANSLATION) == []


def test_an_answer_in_another_format_is_an_error() -> None:
    with pytest.raises(ModelError, match="format"):
        findings({"meaning": "preserved"}, ORIGINAL, TRANSLATION)


def test_escaped_quotation_marks_in_the_reason_are_shown_as_plain_ones() -> None:
    result = answer(meaning="unsure", original_quotes=("wool lining",))

    [warning] = findings(result | {"reason": r"The name \"Tarnfell\""}, ORIGINAL, TRANSLATION)

    assert warning.reason == 'AI check: The name "Tarnfell"'
