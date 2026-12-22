from decimal import Decimal

import pytest

from translation_review.checks.units import Dimension, normalise


@pytest.mark.parametrize(
    ("amount", "unit", "dimension", "expected"),
    [
        ("1", "kg", Dimension.WEIGHT, "1000"),
        ("1", "g", Dimension.WEIGHT, "1"),
        ("1", "lb", Dimension.WEIGHT, "453.59237"),
        ("1", "lbs", Dimension.WEIGHT, "453.59237"),
        ("1", "oz", Dimension.WEIGHT, "28.349523125"),
        ("1", "cm", Dimension.LENGTH, "10"),
        ("1", "m", Dimension.LENGTH, "1000"),
        ("1", "in", Dimension.LENGTH, "25.4"),
        ("1", "inch", Dimension.LENGTH, "25.4"),
        ("1", "inches", Dimension.LENGTH, "25.4"),
        ("1", "ft", Dimension.LENGTH, "304.8"),
        ("30", "°C", Dimension.TEMPERATURE, "30"),
        ("86", "°F", Dimension.TEMPERATURE, "30"),
        ("80", "%", Dimension.PERCENT, "80"),
        ("2", None, Dimension.PLAIN, "2"),
    ],
)
def test_amounts_are_converted_exactly_to_the_base_unit(
    amount: str, unit: str | None, dimension: Dimension, expected: str
) -> None:
    assert normalise(Decimal(amount), unit) == (dimension, Decimal(expected))


def test_unit_capitals_do_not_matter() -> None:
    assert normalise(Decimal(1), "Kg") == (Dimension.WEIGHT, Decimal(1000))
