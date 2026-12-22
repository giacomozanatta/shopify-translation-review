from decimal import Decimal
from enum import Enum, auto


class Dimension(Enum):
    WEIGHT = auto()
    LENGTH = auto()
    TEMPERATURE = auto()
    PERCENT = auto()
    PLAIN = auto()


# Factors to gram and millimetre.
_FACTORS = {
    "kg": (Dimension.WEIGHT, Decimal(1000)),
    "g": (Dimension.WEIGHT, Decimal(1)),
    "lb": (Dimension.WEIGHT, Decimal("453.59237")),
    "lbs": (Dimension.WEIGHT, Decimal("453.59237")),
    "oz": (Dimension.WEIGHT, Decimal("28.349523125")),
    "cm": (Dimension.LENGTH, Decimal(10)),
    "m": (Dimension.LENGTH, Decimal(1000)),
    "in": (Dimension.LENGTH, Decimal("25.4")),
    "inch": (Dimension.LENGTH, Decimal("25.4")),
    "inches": (Dimension.LENGTH, Decimal("25.4")),
    "ft": (Dimension.LENGTH, Decimal("304.8")),
    "°c": (Dimension.TEMPERATURE, Decimal(1)),
    "%": (Dimension.PERCENT, Decimal(1)),
}

UNITS = (*_FACTORS, "°f")


def normalise(amount: Decimal, unit: str | None) -> tuple[Dimension, Decimal]:
    """Convert to gram, millimetre or degree Celsius; other amounts stay as they are."""
    if unit is None:
        return Dimension.PLAIN, amount
    if unit.lower() == "°f":
        return Dimension.TEMPERATURE, (amount - 32) * 5 / 9
    dimension, factor = _FACTORS[unit.lower()]
    return dimension, amount * factor
