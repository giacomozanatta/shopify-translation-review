from collections.abc import Collection
from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated, Literal
from urllib.parse import urlencode

from fastapi import Form, Query

from translation_review.catalogue import Locale
from translation_review.review import ReviewItem

# The languages that translations are made into.
_Language = Literal[Locale.IT, Locale.NL]


class Risk(StrEnum):
    """The severity of a warning, or none for an item without warnings."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    NONE = "none"


@dataclass(frozen=True)
class Filters:
    """What the reviewer chose to see. No language or no risk chosen means all of them."""

    language: Locale | None = None
    risks: tuple[Risk, ...] = ()

    def shows(self, item: ReviewItem) -> bool:
        return self.shows_language(item.translation.locale) and any(
            self.shows_risk(risk) for risk in risks_of(item)
        )

    def shows_language(self, locale: Locale) -> bool:
        return self.language in (None, locale)

    def shows_risk(self, risk: Risk) -> bool:
        return not self.risks or risk in self.risks

    def for_language(self, language: Locale | None) -> "Filters":
        return Filters(language, self.risks)

    def toggled(self, risk: Risk) -> "Filters":
        shown = {other for other in Risk if self.shows_risk(other)}
        return Filters(self.language, _in_order(shown ^ {risk}))

    def url(self, **parameters: str | int) -> str:
        """The page's address with these filters, so that they last from one page to the next."""
        query: list[tuple[str, str | int]] = list(parameters.items())
        if self.language is not None:
            query.append(("language", self.language))
        query += [("risk", risk) for risk in self.risks]
        return f"/?{urlencode(query)}" if query else "/"


def risks_of(item: ReviewItem) -> set[Risk]:
    return {Risk[warning.kind.severity.name] for warning in item.warnings} or {Risk.NONE}


async def filters_from_query(
    language: Annotated[_Language | None, Query()] = None,
    risk: Annotated[list[Risk] | None, Query()] = None,
) -> Filters:
    return Filters(language, _in_order(risk or ()))


async def filters_from_form(
    language: Annotated[_Language | None, Form()] = None,
    risk: Annotated[list[Risk] | None, Form()] = None,
) -> Filters:
    return Filters(language, _in_order(risk or ()))


def _in_order(chosen: Collection[Risk]) -> tuple[Risk, ...]:
    """The chosen levels from high to none. Choosing all is the same as choosing no level."""
    risks = tuple(risk for risk in Risk if risk in chosen)
    return () if len(risks) == len(Risk) else risks
