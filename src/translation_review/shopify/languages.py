from translation_review.catalogue import Locale
from translation_review.shopify.client import ShopifyClient
from translation_review.shopify.operations import shop_locales
from translation_review.stores import StoreError

_NAMES = {Locale.IT: "Italian", Locale.NL: "Dutch"}


class LanguageProblem(StoreError):
    pass


def require_languages(client: ShopifyClient, *, every: bool) -> None:
    """Need English as the main language, and every translation language or at least one."""
    locales = shop_locales(client)
    if not any(is_main and _is_english(locale) for locale, is_main in locales.items()):
        raise LanguageProblem(
            "The store's main language must be English. See Settings, under Languages"
        )
    missing = [name for locale, name in _NAMES.items() if locale not in locales]
    if missing and (every or len(missing) == len(_NAMES)):
        raise LanguageProblem(
            f"Not enabled in the store: {', '.join(missing)}. "
            "Add it in the store's admin, in Settings, under Languages"
        )


def _is_english(locale: str) -> bool:
    return locale.partition("-")[0] == Locale.EN
