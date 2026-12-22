from collections.abc import Mapping


class WriteRefused(Exception):
    pass


def require_write_access(write: bool, environment: Mapping[str, str]) -> None:
    """Refuse any write not asked for, or aimed at a store other than the allowed one."""
    if not write:
        raise WriteRefused("Nothing is written to a store without --write")
    allowed = environment.get("TRANSLATION_REVIEW_ALLOWED_STORE")
    if not allowed:
        raise WriteRefused("Set TRANSLATION_REVIEW_ALLOWED_STORE to the store that may be changed")
    if environment.get("SHOPIFY_STORE") != allowed:
        raise WriteRefused("SHOPIFY_STORE is not the store in TRANSLATION_REVIEW_ALLOWED_STORE")
