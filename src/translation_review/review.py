import json
from collections.abc import Sequence
from dataclasses import dataclass
from hashlib import sha256

from translation_review.catalogue import Catalogue, Field, Source, Translation
from translation_review.checks import check_translation
from translation_review.checks.warnings import Warning
from translation_review.log import Log, LogEntry

_FIELD_ORDER = {field: order for order, field in enumerate(Field)}


@dataclass(frozen=True)
class ReviewItem:
    translation: Translation
    warnings: tuple[Warning, ...]
    fingerprint: str


@dataclass(frozen=True)
class LogLine:
    entry: LogEntry
    product_title: str
    can_be_undone: bool


def review(translation: Translation, protected_names: Sequence[str]) -> ReviewItem:
    warnings = check_translation(translation, protected_names)
    by_severity = sorted(warnings, key=lambda warning: warning.kind.severity, reverse=True)
    return ReviewItem(translation, tuple(by_severity), fingerprint(translation))


def fingerprint(translation: Translation) -> str:
    """Identifies what the reviewer saw, to notice a change before a decision is recorded."""
    seen = [translation.text.value, translation.value, translation.source]
    return sha256(json.dumps(seen).encode()).hexdigest()


def queue(catalogue: Catalogue) -> list[ReviewItem]:
    """The AI-made translations, riskiest first."""
    items = [
        review(translation, catalogue.protected_names)
        for translation in catalogue.translations
        if translation.source is Source.AUTO_TRANSLATED
    ]
    return sorted(items, key=_risk_order)


def log_lines(catalogue: Catalogue, log: Log) -> list[LogLine]:
    """Every decision, newest first."""
    titles = {text.product_id: text.product_title for text in catalogue.texts}
    current = {translation.key: translation for translation in catalogue.translations}
    return [
        LogLine(
            entry,
            titles.get(entry.change.key.product_id, entry.change.key.product_id),
            entry.can_be_undone(current.get(entry.change.key)),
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
