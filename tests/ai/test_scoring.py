from fakes import FakeModel, answer, fact, failing

from translation_review.ai.check import check
from translation_review.ai.scoring import Case, PlantedError, load_cases, sample_cases, score, table
from translation_review.catalogue import Locale
from translation_review.evaluation import evaluate
from translation_review.sample_data import load_catalogue

SWAPPED = Case(
    "swapped",
    "Cotton shell",
    "Esterno in lana",
    Locale.IT,
    (PlantedError("MATERIAL_SWAP", ("lana",)),),
    kept_apart=False,
)
SHELL = fact("shell", "material", "cotton", "", "Cotton shell")
FOUND = answer([SHELL], [SHELL | {"value": "wool", "quote": "Esterno in lana"}])
ELSEWHERE = answer([SHELL], [SHELL | {"value": "wool", "quote": "Esterno"}])


def scored(case: Case, model: FakeModel) -> tuple[int, int, int, int]:
    total = score([(case, check(case.texts, model))]).together
    return total.caught, total.missed, total.false_alarms, total.not_run


def test_error_is_caught_when_its_words_are_marked() -> None:
    assert scored(SWAPPED, FakeModel(lambda _: FOUND)) == (1, 0, 0, 0)


def test_warning_about_other_words_is_a_false_alarm_and_the_error_is_missed() -> None:
    assert scored(SWAPPED, FakeModel(lambda _: ELSEWHERE)) == (0, 1, 1, 0)


def test_unsure_does_not_count_as_caught_or_as_a_false_alarm_at_the_right_place() -> None:
    unsure = answer(meaning="unsure", translation_quotes=("lana",))

    assert scored(SWAPPED, FakeModel(lambda _: unsure)) == (0, 1, 0, 0)


def test_failed_call_is_not_run_and_leaves_the_result_of_the_rules() -> None:
    assert scored(SWAPPED, FakeModel(failing)) == (0, 1, 0, 1)


def test_rules_are_scored_alone_too() -> None:
    weight = Case(
        "weight",
        "Weighs 2 kg",
        "Pesa 3 kg",
        Locale.IT,
        (PlantedError("QUANTITY_MISMATCH", ("3 kg",)),),
        kept_apart=False,
    )

    scores = score([(weight, check(weight.texts, FakeModel()))])

    assert (scores.rules.caught, scores.together.caught) == (1, 1)


def test_table_shows_both_columns() -> None:
    shown = table(score([(SWAPPED, check(SWAPPED.texts, FakeModel(lambda _: FOUND)))]))

    assert [line.split() for line in shown.splitlines()] == [
        ["Rules", "Rules", "and", "AI", "check"],
        ["Caught", "0", "1"],
        ["Missed", "1", "0"],
        ["False", "alarms", "0", "0"],
        ["Not", "run", "-", "0"],
    ]


def test_shipped_cases_are_usable() -> None:
    cases = load_cases()

    assert len({case.name for case in cases}) == len(cases)
    for case in cases:
        for error in case.errors:
            for words in error.words:
                assert words in case.original or words in case.translation, (case.name, words)
    for apart in (True, False):
        chosen = [case for case in cases if case.kept_apart is apart]
        assert any(case.errors for case in chosen)
        assert any(not case.errors for case in chosen)


def test_rules_score_the_same_on_the_sample_data_as_in_the_evaluation_without_the_model() -> None:
    expected = evaluate(load_catalogue())

    rules = score(
        [(case, check(case.texts, FakeModel())) for case in sample_cases(load_catalogue())]
    ).rules

    assert (rules.caught, rules.missed, rules.false_alarms) == (
        len(expected.caught),
        len(expected.missed),
        len(expected.false_alarms),
    )
