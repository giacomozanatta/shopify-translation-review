"""Measures the corrections of the sample translations that have planted errors."""

from collections import Counter
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from difflib import SequenceMatcher

from translation_review.ai.check import AiResult, check
from translation_review.ai.drafts import Draft, with_text, write_correction
from translation_review.ai.model import LanguageModel
from translation_review.catalogue import Catalogue
from translation_review.checks.tags import visible_text
from translation_review.checks.warnings import Severity
from translation_review.review import ReviewItem, review, review_draft, texts_of

_AT_A_TIME = 2


@dataclass(frozen=True)
class Correction:
    errors: tuple[str, ...]
    item: ReviewItem
    draft: Draft
    # The check of the draft, and the draft with its warnings.
    result: AiResult | None
    drafted: ReviewItem | None

    @property
    def gone(self) -> int:
        """Errors whose rule no longer warns, if the AI check of the draft finds nothing."""
        if self.drafted is None or self.result is None or self.result.answer is None:
            return 0
        left = {warning.kind.value for warning in self.drafted.warnings}
        if any(kind.startswith("AI_") for kind in left):
            return 0
        return sum(error not in left for error in self.errors)

    @property
    def new_high_warnings(self) -> int:
        if self.drafted is None:
            return 0
        before, after = (
            Counter(w.reason for w in item.warnings if w.kind.severity is Severity.HIGH)
            for item in (self.item, self.drafted)
        )
        return (after - before).total()

    @property
    def kept_words(self) -> float:
        """The part of the words of the translation that the draft keeps in place."""
        if self.drafted is None:
            return 1
        old, new = (
            visible_text(item.translation.value).text.split() for item in (self.item, self.drafted)
        )
        blocks = SequenceMatcher(None, old, new, autojunk=False).get_matching_blocks()
        return sum(block.size for block in blocks) / len(old)


def correct_samples(
    catalogue: Catalogue,
    known: Mapping[str, AiResult],
    writer: LanguageModel,
    reader: LanguageModel,
) -> list[Correction]:
    def correct(item: ReviewItem) -> Correction:
        translation = item.translation
        texts = texts_of(translation)
        problems = [warning.reason for warning in item.warnings]
        draft = write_correction(texts, problems, catalogue.protected_names, writer)
        result = drafted = None
        if draft.text is not None:
            result = check(with_text(texts, draft.text), reader)
            drafted = review_draft(
                translation, draft.text, catalogue.protected_names, {result.texts_digest: result}
            )
        return Correction(catalogue.labels[translation.key], item, draft, result, drafted)

    items = [
        review(translation, catalogue.protected_names, known)
        for translation in catalogue.translations
        if catalogue.labels.get(translation.key)
    ]
    with ThreadPoolExecutor(_AT_A_TIME) as pool:
        return list(pool.map(correct, items))


def correction_report(corrections: Sequence[Correction]) -> str:
    lines = []
    for correction in corrections:
        key = correction.item.translation.key
        lines.append(
            f"{key.product_id}, {key.field.name.lower()}, {key.locale}: "
            f"{correction.gone} of {len(correction.errors)} gone, "
            f"{correction.kept_words:.0%} of words kept: "
            f"{correction.draft.error or correction.draft.change}"
        )
        if correction.drafted is not None:
            lines += [f"  still warned: {w.reason}" for w in correction.drafted.warnings]
    errors = sum(len(correction.errors) for correction in corrections)
    gone = sum(correction.gone for correction in corrections)
    new = sum(correction.new_high_warnings for correction in corrections)
    kept = sum(correction.kept_words for correction in corrections) / len(corrections)
    lines.append(
        f"\n{gone} of {errors} planted errors gone in {len(corrections)} drafts, "
        f"{new} new high warnings, {kept:.0%} of words kept on average"
    )
    return "\n".join(lines)
