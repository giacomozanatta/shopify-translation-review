from translation_review.catalogue import Field, Locale, ProductText, Source, Translation
from translation_review.checks import check_translation
from translation_review.checks.warnings import Severity, WarningKind


def translation(original: str, value: str) -> Translation:
    text = ProductText("coat", "Coat", 0, Field.DESCRIPTION, original, "digest")
    return Translation(text, Locale.IT, value, Source.AUTO_TRANSLATED, outdated=False)


def test_quantity_and_size_problems_are_both_reported() -> None:
    warnings = check_translation(
        translation("Size EU 42, weighs 2.2 lb", "Taglia IT 46, pesa 2,2 kg"), ()
    )

    assert {warning.kind for warning in warnings} == {
        WarningKind.QUANTITY_MISMATCH,
        WarningKind.SIZE_CHANGED,
    }


def test_faithful_translation_gives_no_warning() -> None:
    assert check_translation(translation("Size M, 2.2 lb", "Taglia M, 1 kg"), ()) == ()


def test_severities_are_ordered_and_belong_to_the_kind() -> None:
    assert Severity.LOW < Severity.MEDIUM < Severity.HIGH
    assert WarningKind.QUANTITY_MISMATCH.severity is Severity.HIGH
    assert WarningKind.AMBIGUOUS_NUMBER.severity is Severity.MEDIUM
    assert WarningKind.UNUSUAL_LENGTH.severity is Severity.LOW
