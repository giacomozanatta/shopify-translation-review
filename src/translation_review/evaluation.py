import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from translation_review.catalogue import Catalogue, TranslationKey
from translation_review.checks import check_translation


class BaselineError(Exception):
    pass


@dataclass(frozen=True)
class Baseline:
    caught: int
    false_alarms: int


@dataclass(frozen=True)
class LabelOutcome:
    key: TranslationKey
    kind: str


@dataclass(frozen=True)
class EvaluationResult:
    caught: tuple[LabelOutcome, ...]
    missed: tuple[LabelOutcome, ...]
    false_alarms: tuple[LabelOutcome, ...]

    def is_worse_than(self, baseline: Baseline) -> bool:
        return len(self.caught) < baseline.caught or len(self.false_alarms) > baseline.false_alarms


def evaluate(catalogue: Catalogue) -> EvaluationResult:
    caught: list[LabelOutcome] = []
    missed: list[LabelOutcome] = []
    false_alarms: list[LabelOutcome] = []
    for translation in catalogue.translations:
        key = translation.key
        labels = catalogue.labels.get(key, ())
        found = [
            warning.kind for warning in check_translation(translation, catalogue.protected_names)
        ]
        for label in labels:
            (caught if label in found else missed).append(LabelOutcome(key, label))
        false_alarms += [LabelOutcome(key, kind) for kind in found if kind not in labels]
    return EvaluationResult(tuple(caught), tuple(missed), tuple(false_alarms))


def read_baseline(path: Path) -> Baseline:
    try:
        content = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise BaselineError(f"cannot read {path}: {error}") from error
    match content:
        case {"caught": int(caught), "false_alarms": int(false_alarms)}:
            return Baseline(caught, false_alarms)
        case _:
            raise BaselineError(f"{path} must hold the numbers caught and false_alarms")


def report(result: EvaluationResult) -> str:
    return "\n\n".join(
        (
            _group("Caught", result.caught),
            _group("Missed", result.missed),
            _group("False alarms", result.false_alarms),
        )
    )


def _group(title: str, outcomes: Sequence[LabelOutcome]) -> str:
    lines = [f"{title} ({len(outcomes)})"]
    for outcome in outcomes:
        key = outcome.key
        lines.append(f"  {key.product_id}, {key.field.name.lower()}, {key.locale}: {outcome.kind}")
    return "\n".join(lines)
