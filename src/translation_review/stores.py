from typing import Protocol

from translation_review.catalogue import Catalogue


class StoreError(Exception):
    """What went wrong at the store. Never holds a request, because requests carry the token."""


class TranslationStore(Protocol):
    def catalogue(self) -> Catalogue: ...

    def refresh(self, product_id: str) -> None:
        """Read one product again, so that the catalogue shows it as it is now."""


class SampleStore:
    """Stands in for a real store. It never changes: decisions stay in the log."""

    def __init__(self, catalogue: Catalogue) -> None:
        self._catalogue = catalogue

    def catalogue(self) -> Catalogue:
        return self._catalogue

    def refresh(self, product_id: str) -> None:
        pass
