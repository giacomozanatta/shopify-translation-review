import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from hashlib import sha256
from types import MappingProxyType

from translation_review.ai.check import AiResult, TextPair
from translation_review.ai.findings import findings
from translation_review.catalogue import (
    Catalogue,
    Field,
    Locale,
    ProductText,
    Source,
    Translation,
    TranslationKey,
)
from translation_review.checks import check_translation
from translation_review.checks.warnings import Warning
from translation_review.log import Log, LogEntry, LogView

NO_RESULTS: Mapping[str, AiResult] = MappingProxyType({})
_FIELD_ORDER = {field: order for order, field in enumerate(Field)}


@dataclass(frozen=True)
class ReviewItem:
    translation: Translation
    warnings: tuple[Warning, ...]
    fingerprint: str
    ai_result: AiResult | None = None


@dataclass(frozen=True)
class MissingText:
    """A text without a translation in a language that it should have one in."""

    text: ProductText
    locale: Locale


@dataclass(frozen=True)
class LogLine:
    entry: LogEntry
    product_title: str
    can_be_undone: bool


def review(
    translation: Translation,
    protected_names: Sequence[str],
    ai_results: Mapping[str, AiResult] = NO_RESULTS,
) -> ReviewItem:
    """Check with the rules, and add what the model found earlier in the same texts."""
    warnings = list(check_translation(translation, protected_names))
    ai_result = ai_results.get(texts_of(translation).digest)
    if ai_result is not None and ai_result.answer is not None:
        warnings += findings(ai_result.answer, translation.text.value, translation.value)
    by_severity = sorted(warnings, key=lambda warning: warning.kind.severity, reverse=True)
    return ReviewItem(translation, tuple(by_severity), fingerprint(translation), ai_result)


def review_draft(
    translation: Translation,
    text: str,
    protected_names: Sequence[str],
    ai_results: Mapping[str, AiResult],
) -> ReviewItem:
    """Check a new text as if it were already the translation of the current original."""
    drafted = replace(translation, value=text, outdated=False)
    return review(drafted, protected_names, ai_results)


def texts_of(translation: Translation) -> TextPair:
    return TextPair(translation.text.value, translation.value, Locale.EN, translation.locale)


def fingerprint(translation: Translation) -> str:
    """Identifies what the reviewer saw, to notice a change before a decision is recorded."""
    seen = [
        translation.text.value,
        translation.value,
        translation.source,
        translation.outdated,
    ]
    return sha256(json.dumps(seen).encode()).hexdigest()


def queue(
    catalogue: Catalogue, ai_results: Mapping[str, AiResult] = NO_RESULTS
) -> list[ReviewItem]:
    """The translations no person has reviewed for the current original, riskiest first.

    Those of unknown origin are left out unless they are outdated.
    """
    items = [
        review(translation, catalogue.protected_names, ai_results)
        for translation in catalogue.translations
        if translation.source is Source.AUTO_TRANSLATED or translation.outdated
    ]
    return sorted(items, key=_risk_order)


def missing(catalogue: Catalogue) -> list[MissingText]:
    """The texts to translate, by product, field and language."""
    translated = {translation.key for translation in catalogue.translations}
    texts = sorted(catalogue.texts, key=lambda text: (text.position, _FIELD_ORDER[text.field]))
    return [
        MissingText(text, locale)
        for text in texts
        for locale in catalogue.languages
        if TranslationKey(text.product_id, text.field, locale) not in translated
    ]


def log_lines(view: LogView, log: Log) -> list[LogLine]:
    """Every decision, newest first."""
    titles = {text.product_id: text.product_title for text in view.catalogue.texts}
    return [
        LogLine(
            entry,
            titles.get(entry.change.key.product_id, entry.change.key.product_id),
            entry.id in view.undoable,
        )
        for entry in reversed(log.entries())
    ]


def _risk_order(item: ReviewItem) -> tuple[int, int, int, int, str]:
    highest = max((warning.kind.severity for warning in item.warnings), default=0)
    text = item.translation.text
    return (
        -highest,
        -len(item.warnings),
        text.position,
        _FIELD_ORDER[text.field],
        item.translation.locale,
    )
