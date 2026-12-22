from dataclasses import dataclass

from translation_review.catalogue import Catalogue


@dataclass(frozen=True)
class SampleStore:
    """Stands in for a real store. It never changes: decisions stay in the log."""

    catalogue: Catalogue
