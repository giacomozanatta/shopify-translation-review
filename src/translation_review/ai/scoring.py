import json
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from importlib.resources import files
from typing import Any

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
from translation_review.checks.warnings import Span, Warning, WarningKind


@dataclass(frozen=True)
class PlantedError:
    """A known error, with the words that show it. Errors in the HTML have none."""

    kind: str
    words: tuple[str, ...]


@dataclass(frozen=True)
class Case:
    name: str
    original: str
    translation: str
    language: Locale
    errors: tuple[PlantedError, ...]
    kept_apart: bool
    outdated: bool = False
    protected_names: tuple[str, ...] = ()
    is_sample: bool = False
    field: Field = Field.DESCRIPTION

    @property
    def texts(self) -> TextPair:
        return TextPair(self.original, self.translation, Locale.EN, self.language)

    def rule_warnings(self) -> tuple[Warning, ...]:
        text = ProductText(self.name, self.name, 0, self.field, self.original, "")
        translation = Translation(
            text, self.language, self.translation, Source.AUTO_TRANSLATED, self.outdated
        )
        return check_translation(translation, self.protected_names)


@dataclass
class Score:
    caught: int = 0
    missed: int = 0
    false_alarms: int = 0
    not_run: int = 0


@dataclass(frozen=True)
class Scores:
    rules: Score
    together: Score


def load_cases() -> list[Case]:
    return [
        Case(
            entry["name"],
            entry["original"],
            entry["translation"],
            Locale(entry["language"]),
            tuple(PlantedError(kind, tuple(words)) for kind, words in entry["errors"].items()),
            entry["kept_apart"],
        )
        for entry in _content()["cases"]
    ]


def sample_cases(catalogue: Catalogue) -> list[Case]:
    """The sample translations, with the words of their planted errors."""
    words: dict[str, dict[str, list[str]]] = _content()["sample_error_words"]
    return [
        Case(
            name := _name(translation.key),
            translation.text.value,
            translation.value,
            translation.locale,
            tuple(
                PlantedError(label, tuple(words.get(name, {}).get(label, ())))
                for label in catalogue.labels.get(translation.key, ())
            ),
            kept_apart=False,
            outdated=translation.outdated,
            protected_names=catalogue.protected_names,
            is_sample=True,
            field=translation.text.field,
        )
        for translation in catalogue.translations
    ]


def score(checked: Iterable[tuple[Case, AiResult]]) -> Scores:
    rules, together = Score(), Score()
    for case, result in checked:
        found = {warning.kind for warning in case.rule_warnings()}
        labels = {error.kind for error in case.errors}
        ai_warnings: list[Warning] = []
        if result.answer is None:
            together.not_run += 1
        else:
            ai_warnings = findings(result.answer, case.original, case.translation)
        for error in case.errors:
            by_rules = error.kind in found
            by_model = any(
                _is_about(warning, case, error)
                for warning in ai_warnings
                if warning.kind is not WarningKind.AI_UNSURE
            )
            rules.caught += by_rules
            rules.missed += not by_rules
            together.caught += by_rules or by_model
            together.missed += not (by_rules or by_model)
        wrong_rules = sum(warning.kind not in labels for warning in case.rule_warnings())
        rules.false_alarms += wrong_rules
        together.false_alarms += wrong_rules + sum(
            not any(_is_about(warning, case, error) for error in case.errors)
            for warning in ai_warnings
        )
    return Scores(rules, together)


def details(checked: Iterable[tuple[Case, AiResult]]) -> Iterator[str]:
    """What the model added, missed or could not check, one line each."""
    for case, result in checked:
        if result.answer is None:
            yield f"{case.name}: not run, {result.error}"
            continue
        warnings = findings(result.answer, case.original, case.translation)
        for warning in warnings:
            about = [error.kind for error in case.errors if _is_about(warning, case, error)]
            yield f"{case.name}: {', '.join(about) or 'FALSE ALARM'}: {warning.reason}"
        for error in case.errors:
            if error.words and not any(_is_about(w, case, error) for w in warnings):
                yield f"{case.name}: {error.kind} not found by the AI check"


def table(scores: Scores) -> str:
    rows = [
        ("", "Rules", "Rules and AI check"),
        ("Caught", scores.rules.caught, scores.together.caught),
        ("Missed", scores.rules.missed, scores.together.missed),
        ("False alarms", scores.rules.false_alarms, scores.together.false_alarms),
        ("Not run", "-", scores.together.not_run),
    ]
    return "\n".join(f"{name:<14}{rules:>7}{both:>21}" for name, rules, both in rows)


def _is_about(warning: Warning, case: Case, error: PlantedError) -> bool:
    return any(
        _marks(warning.original_spans, case.original, words)
        or _marks(warning.translation_spans, case.translation, words)
        for words in error.words
    )


def _marks(spans: Sequence[Span], text: str, words: str) -> bool:
    start = text.find(words)
    return start >= 0 and any(
        span.start < start + len(words) and start < span.end for span in spans
    )


def _name(key: TranslationKey) -> str:
    return f"{key.product_id}, {key.field.name.lower()}, {key.locale}"


def _content() -> dict[str, Any]:
    source = files("translation_review.sample_data").joinpath("ai_cases.json")
    content: dict[str, Any] = json.loads(source.read_text(encoding="utf-8"))
    return content
