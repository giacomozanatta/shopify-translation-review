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
    """The highest severity among an item's warnings."""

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
        return self.shows_language(item) and (not self.risks or risk_of(item) in self.risks)

    def shows_language(self, item: ReviewItem) -> bool:
        return self.language in (None, item.translation.locale)

    def shows_risk(self, risk: Risk) -> bool:
        return not self.risks or risk in self.risks

    def for_language(self, language: Locale | None) -> "Filters":
        return Filters(language, self.risks)

    def url(self, **parameters: str | int) -> str:
        """The page's address with these filters, so that they last from one page to the next."""
        query: list[tuple[str, str | int]] = list(parameters.items())
        if self.language is not None:
            query.append(("language", self.language))
        query += [("risk", risk) for risk in self.risks]
        return f"/?{urlencode(query)}" if query else "/"


def risk_of(item: ReviewItem) -> Risk:
    if not item.warnings:
        return Risk.NONE
    return Risk[max(warning.kind.severity for warning in item.warnings).name]


async def filters_from_query(
    language: Annotated[_Language | None, Query()] = None,
    risk: Annotated[list[Risk] | None, Query()] = None,
) -> Filters:
    return _filters(language, risk)


async def filters_from_form(
    language: Annotated[_Language | None, Form()] = None,
    risk: Annotated[list[Risk] | None, Form()] = None,
) -> Filters:
    return _filters(language, risk)


def _filters(language: Locale | None, chosen: list[Risk] | None) -> Filters:
    risks = tuple(risk for risk in Risk if risk in (chosen or ()))
    return Filters(language, () if len(risks) == len(Risk) else risks)
