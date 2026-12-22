import pytest
from fake_store import FakeStore

from translation_review.catalogue import Catalogue
from translation_review.review import ReviewItem, queue
from translation_review.sample_data import load_catalogue
from translation_review.shopify.languages import LanguageProblem
from translation_review.shopify.sample_loader import load_sample, reset_sample
from translation_review.shopify.store import ShopifyStore


def load(fake: FakeStore, write: bool = True) -> str:
    lines: list[str] = []
    load_sample(fake.client(allow_writes=write), write, lines.append)
    return "\n".join(lines)


def reset(fake: FakeStore, write: bool = True) -> str:
    lines: list[str] = []
    reset_sample(fake.client(allow_writes=write), write, lines.append)
    return "\n".join(lines)


def add_product(fake: FakeStore, handle: str, *tags: str) -> str:
    fake._create({"product": {"title": "Own product", "handle": handle, "tags": list(tags)}})
    return str(fake.created[-1]["id"])


def seen(catalogue: Catalogue) -> list[tuple[object, ...]]:
    def details(item: ReviewItem) -> tuple[object, ...]:
        text = item.translation.text
        return text.product_title, text.field, item.translation.locale, item.warnings

    return [details(item) for item in queue(catalogue)]


def states(catalogue: Catalogue) -> set[tuple[str, str, bool]]:
    return {(t.value, t.source, t.outdated) for t in catalogue.translations}


def test_loaded_store_shows_the_same_queue_as_the_demo() -> None:
    fake = FakeStore()
    load(fake)

    sample = load_catalogue()
    loaded = ShopifyStore(fake.client(), sample.protected_names).catalogue()

    assert seen(loaded) == seen(sample)
    assert states(loaded) == states(sample)


def test_products_are_tagged_drafts_with_the_sample_handles() -> None:
    fake = FakeStore()
    load(fake)

    assert len(fake.created) == 10
    assert {product["status"] for product in fake.created} == {"DRAFT"}
    assert all(product["tags"] == ["translation-review-demo"] for product in fake.created)
    assert fake.created[0]["handle"] == "nordvik-alpine-parka"


def test_without_writing_the_plan_is_shown_and_nothing_changes() -> None:
    fake = FakeStore()

    output = load(fake, write=False)

    assert output.count("Would create") == 10
    assert "nordvik-alpine-parka" in output
    assert fake.mutations == []


def test_loading_again_updates_the_same_products() -> None:
    fake = FakeStore()
    load(fake)

    output = load(fake)

    assert len(fake.created) == 10
    assert output.count("Updated") == 10
    sample = load_catalogue()
    assert seen(ShopifyStore(fake.client(), sample.protected_names).catalogue()) == seen(sample)


def test_own_products_with_the_same_handle_or_a_similar_tag_are_left_alone() -> None:
    fake = FakeStore()
    same_handle = add_product(fake, "nordvik-alpine-parka", "winter")
    similar_tag = add_product(fake, "other", "translation-review-demo-old")
    before = [dict(fake.products[same_handle]), dict(fake.products[similar_tag])]

    load(fake)
    reset(fake)

    assert list(fake.products.values()) == before


def test_description_changed_by_the_store_is_reported() -> None:
    fake = FakeStore()
    fake.stored_as = lambda description: description.replace("<br>", "<br />")

    output = load(fake)

    [line] = [line for line in output.splitlines() if "differs" in line]
    assert "nordvik-tarnfell-rain-shell" in line


@pytest.mark.parametrize("locales", [["en", "it"], ["en"], ["it", "en", "nl"]])
def test_missing_language_or_other_main_language_stops_before_any_change(
    locales: list[str],
) -> None:
    fake = FakeStore()
    fake.locales = locales

    with pytest.raises(LanguageProblem, match="Settings"):
        load(fake)

    assert fake.mutations == []


def test_reset_deletes_only_the_loaded_products() -> None:
    fake = FakeStore()
    own = add_product(fake, "own", "winter")
    load(fake)

    assert reset(fake, write=False).count("Would delete") == 10
    assert len(fake.products) == 11

    assert reset(fake).count("Deleted") == 10
    assert list(fake.products) == [own]


def test_reset_of_a_store_without_sample_products_says_so() -> None:
    assert "no sample products" in reset(FakeStore())
