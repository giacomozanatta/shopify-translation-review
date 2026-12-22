import re
import time
from collections.abc import Iterator
from dataclasses import replace
from datetime import timedelta
from hashlib import sha256
from html import unescape

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from conftest import NO_WARNINGS, WITH_SCRIPT, WRONG_WEIGHT, EditableStore, find
from translation_review.catalogue import Catalogue, Locale, Source, TranslationKey
from translation_review.decisions import Decisions, StoreDecisions
from translation_review.log import Log
from translation_review.review import fingerprint
from translation_review.stores import SampleStore, StoreError
from translation_review.web.app import Mode, create_app

POLICY = (
    "default-src 'none'; style-src 'self'; form-action 'self'; "
    "frame-ancestors 'none'; base-uri 'none'"
)


def open_page(decisions: Decisions, mode: Mode = Mode.DEMO) -> TestClient:
    return TestClient(create_app(decisions, mode, "Example store"), base_url="http://127.0.0.1")


@pytest.fixture
def client(decisions: Decisions) -> Iterator[TestClient]:
    with open_page(decisions) as client:
        yield client


def token(client: TestClient) -> str:
    match = re.search(r'name="csrf_token" value="([^"]+)"', client.get("/").text)
    assert match is not None
    return match[1]


def form(client: TestClient, decisions: Decisions, key: TranslationKey) -> dict[str, str]:
    translation = find(decisions.catalogue(), key)
    assert translation is not None
    return {
        "csrf_token": token(client),
        "product_id": key.product_id,
        "field": key.field.value,
        "locale": key.locale.value,
        "fingerprint": fingerprint(translation),
    }


def rows(page: Response) -> list[str]:
    return page.text.split('<li class="entry">')[1:]


def message(page: Response) -> str:
    [found] = re.findall(r'<div class="message.*?</div>', page.text, re.DOTALL)
    return words(found)


def items(page: Response) -> list[str]:
    return re.findall(r"<article.*?</article>", page.text, re.DOTALL)


def words(html: str) -> str:
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", html)).split())


def test_request_for_another_host_is_refused(client: TestClient) -> None:
    assert client.get("/", headers={"Host": "attacker.example"}).status_code == 400


@pytest.mark.parametrize("wrong", [None, "", "guess", "é"])
@pytest.mark.parametrize("path", ["/decisions", "/undo"])
def test_post_without_the_page_token_changes_nothing(
    client: TestClient, decisions: Decisions, log: Log, path: str, wrong: str | None
) -> None:
    data = form(client, decisions, WRONG_WEIGHT) | {"action": "approve", "entry_id": "1"}
    del data["csrf_token"]
    if wrong is not None:
        data["csrf_token"] = wrong

    response = client.post(path, data=data, follow_redirects=False)

    assert response.status_code == 403
    assert log.entries() == []


def test_incomplete_post_without_the_page_token_is_forbidden(client: TestClient) -> None:
    assert client.post("/decisions", data={"action": "approve"}).status_code == 403


def test_every_response_carries_the_security_headers(client: TestClient) -> None:
    responses = [
        client.get("/"),
        client.get("/?view=history"),
        client.get("/page.css"),
        client.get("/nowhere"),
        client.get("/", headers={"Host": "attacker.example"}),
        client.post("/decisions"),
    ]

    assert [response.status_code for response in responses] == [200, 200, 200, 404, 400, 403]
    for response in responses:
        assert response.headers["Content-Security-Policy"] == POLICY
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["Referrer-Policy"] == "no-referrer"


def test_generated_api_pages_are_not_served(client: TestClient) -> None:
    assert [client.get(path).status_code for path in ("/docs", "/redoc", "/openapi.json")] == [
        404,
        404,
        404,
    ]


def test_store_markup_is_shown_as_escaped_text(client: TestClient) -> None:
    page = client.get("/").text

    assert "alert(1)" in page
    assert "&lt;script&gt;" in page
    assert "<script" not in page.lower()


def test_page_uses_only_its_own_stylesheet(client: TestClient) -> None:
    for path in ("/", "/?view=missing", "/?view=history"):
        page = client.get(path).text
        [link] = re.findall(r"<link [^>]*>", page)
        assert re.fullmatch(r'<link rel="stylesheet" href="/page\.css\?v=\w+">', link)
        assert not re.search(r"<[^>]*\sstyle=|<style|<img|(?:src|href|action)=\"(?!/)", page)

    stylesheet = client.get("/page.css")
    assert stylesheet.headers["Content-Type"].startswith("text/css")
    assert ":focus-visible" in stylesheet.text


def test_changed_stylesheet_gets_a_new_address_so_that_browsers_do_not_use_the_old_one(
    client: TestClient,
) -> None:
    [version] = re.findall(r'href="/page\.css\?v=(\w+)"', client.get("/").text)
    content = client.get(f"/page.css?v={version}").content

    assert sha256(content).hexdigest().startswith(version)
    assert len(version) >= 8


def test_browser_does_not_refill_forms_from_an_earlier_page(client: TestClient) -> None:
    forms = re.findall(r"<form [^>]*>", client.get("/").text)

    assert forms
    assert all('autocomplete="off"' in tag for tag in forms)


def test_item_shows_texts_language_field_origin_and_reason(client: TestClient) -> None:
    [row] = [row for row in items(client.get("/")) if "2.2 lb" in row]
    text = words(row)

    for expected in ("Warm Coat", "Description", "Italian", "AI-made", "High"):
        assert expected in text
    assert '"2.2 lb" in the original became "2,2 kg"' in text
    opening, closing = (f'<span class="tag">&lt;{tag}&gt;</span>' for tag in ("p", "/p"))
    assert f"{opening}Weighs <mark>2.2 lb</mark>{closing}" in row
    assert f"{opening}Pesa <mark>2,2 kg</mark>{closing}" in row
    assert "<p>Weighs <mark>2.2 lb</mark></p>" in row
    assert "<p>Pesa <mark>2,2 kg</mark></p>" in row


def test_each_warning_shows_its_risk_level_as_a_word(every_level: Catalogue, log: Log) -> None:
    page = open_page(Decisions(SampleStore(every_level), log)).get("/")

    risks = [words(risk) for risk in re.findall(r'<span class="risk[^>]*>.*?</span>', page.text)]
    assert risks == ["High", "Medium", "Low"]


@pytest.fixture
def every_level(catalogue: Catalogue) -> Catalogue:
    translation = find(catalogue, WRONG_WEIGHT)
    assert translation is not None
    text = replace(translation.text, value="<ul><li>1 kg<br></li></ul>")
    changed = replace(translation, text=text, value="<ul>2 kg</ul>")
    return replace(catalogue, translations=(changed,))


def test_item_without_warnings_says_only_that_none_were_found(client: TestClient) -> None:
    page = client.get("/")

    last = words(items(page)[-1])
    assert "Cappotto caldo" in last
    assert "No warnings found" in last
    assert "correct" not in page.text.lower()


@pytest.mark.parametrize(
    ("mode", "badge"), [(Mode.DEMO, "Demo"), (Mode.TEST, "Test mode"), (Mode.LIVE, "Live")]
)
def test_every_page_shows_the_mode_and_the_store(
    decisions: Decisions, mode: Mode, badge: str
) -> None:
    client = open_page(decisions, mode)

    for path in ("/", "/?view=missing", "/?view=history"):
        header = client.get(path).text.partition("</header>")[0]
        assert f"{badge} Example store" in words(header)


def test_notice_about_the_checks_is_only_on_the_items_to_review(client: TestClient) -> None:
    notice = "Automatic checks can miss errors. Read before approving."

    assert words(client.get("/").text).count(notice) == 1
    assert notice not in words(client.get("/?view=history").text)


def test_items_with_warnings_are_open_and_the_others_are_closed(client: TestClient) -> None:
    listed = items(client.get("/"))
    is_open = [bool(re.search(r'<details class="body" open>', item)) for item in listed]

    assert is_open == ["No warnings found" not in item for item in listed]
    assert set(is_open) == {True, False}
    closed = listed[is_open.index(False)]
    assert "Approve" in closed.partition("</summary>")[2]
    assert "Approve" not in words(closed.partition("</summary>")[0])


def test_buttons_are_in_order_of_use(client: TestClient) -> None:
    item = items(client.get("/"))[0]
    found = re.findall(r"<(?:button|summary)[^>]*>\s*(Approve|Edit|Reject|Save)", item)

    assert found == ["Approve", "Edit", "Save", "Reject"]
    assert re.search(r'<button [^>]*class="main"[^>]*>Approve', item)


@pytest.mark.parametrize(
    ("original", "value", "starts_with_html"),
    [
        ("<p>Weighs 2 kg</p>", "<p>Pesa 3 kg</p>", False),
        ("<p>Dry</p>", "<p>Asciutto</p><script>x</script>", True),
        ("<p>Dry</p>", "<p>Asciutto", False),
        ("<p>Dry</p>", "<p><b>Asciutto</p>", True),
        ("<ul><li>a</li><li>b</li></ul>", "<ul><li>a b</li></ul>", True),
        ("one<br>two", "uno due", True),
    ],
)
def test_source_is_shown_first_only_when_a_warning_is_about_the_html(
    catalogue: Catalogue, log: Log, original: str, value: str, starts_with_html: bool
) -> None:
    translation = find(catalogue, WRONG_WEIGHT)
    assert translation is not None
    changed = replace(translation, text=replace(translation.text, value=original), value=value)
    store = SampleStore(replace(catalogue, translations=(changed,)))

    [item] = items(open_page(Decisions(store, log)).get("/"))

    [toggle] = re.findall(r'<input type="checkbox"[^>]*>', item)
    assert "Show HTML" in words(item)
    assert (" checked" in toggle) is starts_with_html


def test_title_is_shown_as_written_without_an_html_view(catalogue: Catalogue, log: Log) -> None:
    translation = find(catalogue, NO_WARNINGS)
    assert translation is not None
    changed = replace(translation, value="Cappotto &amp; caldo")
    store = SampleStore(replace(catalogue, translations=(changed,)))

    [item] = items(open_page(Decisions(store, log)).get("/"))

    assert "Show HTML" not in item
    assert "Cappotto &amp;amp; caldo" in item


def test_published_product_can_be_viewed_in_the_language_of_the_item(
    catalogue: Catalogue, log: Log
) -> None:
    pages = {("coat", Locale.IT): "https://example.com/it/products/coat?a=1&b=2"}
    client = open_page(Decisions(SampleStore(replace(catalogue, product_pages=pages)), log))

    listed = items(client.get("/"))

    for item in listed:
        links = re.findall(r"<a [^>]*>.*?</a>", item, re.DOTALL)
        assert len(links) == ("Warm Coat" in item)
        for link in links:
            assert 'href="https://example.com/it/products/coat?a=1&amp;b=2"' in link
            assert 'target="_blank" rel="noopener noreferrer"' in link
            assert words(link) == "View in store"
            assert '<svg aria-hidden="true"' in link
    assert any("Warm Coat" in item for item in listed)


def test_demo_has_no_links_to_a_store(client: TestClient) -> None:
    assert "View in store" not in client.get("/").text


@pytest.mark.parametrize(
    ("data", "said"),
    [
        ({"action": "approve"}, "Approved: Warm Coat, Italian description Undo"),
        (
            {"action": "edit", "value": "<p>Pesa 1 kg</p>"},
            "Edited: Warm Coat, Italian description Undo",
        ),
        (
            {"action": "reject", "confirmed": "1"},
            "Rejected: Warm Coat, Italian description Undo",
        ),
    ],
)
@pytest.mark.parametrize("live", [False, True])
def test_decision_is_named_in_one_line_with_undo(
    decisions: Decisions,
    writing: StoreDecisions,
    log: Log,
    data: dict[str, str],
    said: str,
    live: bool,
) -> None:
    chosen = writing if live else decisions
    client = open_page(chosen)

    page = client.post("/decisions", data=form(client, chosen, WRONG_WEIGHT) | data)

    entry = log.entries()[-1]
    assert page.url.params["notice"] == str(entry.id)
    assert message(page) == said
    assert f'name="entry_id" value="{entry.id}"' in page.text.partition("<article")[0]

    undone = client.post("/undo", data={"csrf_token": token(client), "entry_id": str(entry.id)})
    assert message(undone) == "Undone: Warm Coat, Italian description Undo"


def test_reject_asks_for_confirmation_first(
    client: TestClient, decisions: Decisions, log: Log
) -> None:
    data = form(client, decisions, WRONG_WEIGHT) | {"action": "reject"}

    response = client.post("/decisions", data=data)

    assert log.entries() == []
    assert response.url.params["confirm_reject"] == "coat:body_html:it"
    text = words(response.text)
    assert "Automatic translation may add it again" in text
    assert "edit it instead" in text
    assert 'name="confirmed" value="1"' in response.text


def test_reject_warns_about_the_store_only_when_it_is_changed(decisions: Decisions) -> None:
    said = "It will be removed from the store"
    path = "/?confirm_reject=coat:body_html:it"

    assert said in message(open_page(decisions, Mode.LIVE).get(path))
    assert said not in message(open_page(decisions, Mode.TEST).get(path))


@pytest.mark.parametrize("action", ["approve", "edit", "reject"])
def test_decision_on_a_changed_text_shows_the_new_version_with_fresh_warnings(
    client: TestClient, decisions: Decisions, log: Log, action: str
) -> None:
    stale = form(client, decisions, NO_WARNINGS) | {"action": action, "value": "x"}
    decisions.edit(NO_WARNINGS, stale["fingerprint"], "Cappotto caldo 7 kg")
    entries = log.entries()

    response = client.post("/decisions", data=stale)

    assert log.entries() == entries
    assert response.url.params["changed"] == "coat:title:it"
    assert "the text changed" in message(response)
    first = words(items(response)[0])
    assert "Cappotto caldo 7 kg" in first
    assert '"7 kg" in the translation is not in the original' in first


def test_decision_on_a_removed_translation_says_it_is_gone(
    client: TestClient, decisions: Decisions
) -> None:
    stale = form(client, decisions, WRONG_WEIGHT) | {"action": "approve"}
    decisions.reject(WRONG_WEIGHT, stale["fingerprint"])

    response = client.post("/decisions", data=stale)

    assert response.status_code == 200
    assert "the translation no longer exists" in message(response)


@pytest.mark.parametrize("value", [None, "", " \r\n "])
def test_edit_without_text_is_refused(
    client: TestClient, decisions: Decisions, log: Log, value: str | None
) -> None:
    data = form(client, decisions, WRONG_WEIGHT) | {"action": "edit"}
    if value is not None:
        data["value"] = value

    assert client.post("/decisions", data=data).status_code == 422
    assert log.entries() == []


def test_line_breaks_sent_by_the_browser_are_saved_as_in_the_store(
    client: TestClient, decisions: Decisions, log: Log
) -> None:
    data = form(client, decisions, WRONG_WEIGHT) | {"action": "edit", "value": "uno\r\ndue"}

    client.post("/decisions", data=data)

    [entry] = log.entries()
    assert entry.change.after is not None
    assert entry.change.after.value == "uno\ndue"


def test_refused_undo_gives_the_reason(client: TestClient, decisions: Decisions, log: Log) -> None:
    data = form(client, decisions, WRONG_WEIGHT)
    entry = decisions.approve(WRONG_WEIGHT, data["fingerprint"])
    decisions.undo(entry)
    entries = log.entries()

    response = client.post(
        "/undo", data={"csrf_token": data["csrf_token"], "entry_id": str(entry.id)}
    )

    assert log.entries() == entries
    assert response.url.params["refused"] == str(entry.id)
    assert (
        message(response) == "Not undone: Warm Coat, Italian description. The text changed since."
    )


def test_unknown_entries_and_translations_are_not_found(client: TestClient) -> None:
    data = {"csrf_token": token(client), "entry_id": "99"}

    assert client.post("/undo", data=data).status_code == 404
    assert client.get("/?notice=99").status_code == 404
    assert client.get("/?refused=99").status_code == 404
    assert client.get("/?changed=nonsense").status_code == 404


def test_history_lists_newest_first_and_offers_undo_only_where_possible(
    decisions: Decisions, catalogue: Catalogue, log: Log
) -> None:
    for text in ("first", "second"):
        translation = find(decisions.catalogue(), WRONG_WEIGHT)
        assert translation is not None
        decisions.edit(WRONG_WEIGHT, fingerprint(translation), text)

    restarted = open_page(Decisions(SampleStore(catalogue), log))
    newest, oldest = rows(restarted.get("/?view=history"))

    assert "second" in newest
    assert 'action="/undo"' in newest
    assert 'name="entry_id" value="2"' in newest
    assert "second" not in oldest
    assert 'action="/undo"' not in oldest


def test_decision_on_an_original_that_changed_stays_in_the_history_without_undo(
    decisions: Decisions, catalogue: Catalogue, log: Log
) -> None:
    translation = find(catalogue, WRONG_WEIGHT)
    assert translation is not None
    decisions.undo(decisions.approve(WRONG_WEIGHT, fingerprint(translation)))
    text = replace(translation.text, value="<p>Weighs 3 lb</p>", digest="another digest")
    changed = replace(
        catalogue,
        texts=tuple(text if t == translation.text else t for t in catalogue.texts),
        translations=tuple(
            replace(t, text=text) if t.text == translation.text else t
            for t in catalogue.translations
        ),
    )

    page = open_page(Decisions(SampleStore(changed), log)).get("/?view=history")

    assert len(rows(page)) == 2
    assert 'action="/undo"' not in page.text


def test_history_line_names_the_decision_and_opens_to_its_text(
    client: TestClient, decisions: Decisions, log: Log, local_time: None
) -> None:
    seen = form(client, decisions, WRONG_WEIGHT)["fingerprint"]
    entry = decisions.approve(WRONG_WEIGHT, seen)

    [row] = rows(client.get("/?view=history"))
    line, _, details = row.partition("</summary>")

    assert "<details>" in row
    local = entry.created_at + timedelta(hours=5)
    shown = f"{local:%-d %b %Y, %H:%M}"
    assert words(line) == f"Approved Warm Coat Italian Description {shown} Saved locally"
    assert "<p>Pesa 2,2 kg</p>" in details
    assert "<ins>" not in details
    assert "UTC" not in row


@pytest.fixture
def local_time(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """A computer five hours ahead of UTC."""
    monkeypatch.setenv("TZ", "Example-5")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


def test_history_of_an_edit_shows_only_what_changed(
    client: TestClient, decisions: Decisions
) -> None:
    seen = form(client, decisions, WRONG_WEIGHT)["fingerprint"]
    decisions.edit(WRONG_WEIGHT, seen, "<p>Pesa 1 kg</p>")

    [row] = rows(client.get("/?view=history"))

    assert "<del>2,2</del>" in row
    assert "<ins>1</ins>" in row
    assert words(row.partition("</summary>")[2]).startswith("Pesa 2,2 1 kg")


def test_history_of_a_reject_shows_the_removed_text(
    client: TestClient, decisions: Decisions
) -> None:
    decisions.reject(WITH_SCRIPT, form(client, decisions, WITH_SCRIPT)["fingerprint"])

    page = client.get("/?view=history")

    assert "<p>Droog</p>" in page.text
    assert "alert(1)" not in page.text


def test_queue_and_history_link_to_each_other(client: TestClient) -> None:
    assert 'href="/?view=history"' in client.get("/").text
    assert 'href="/"' in client.get("/?view=history").text


def test_unconfirmed_write_is_shown_on_every_view(
    client: TestClient, decisions: Decisions, log: Log
) -> None:
    approved = decisions.approve(WITH_SCRIPT, form(client, decisions, WITH_SCRIPT)["fingerprint"])
    assert "Unconfirmed" not in client.get("/").text
    started = log.record_started(approved.change)

    for path in ("/", "/?view=missing", "/?view=history"):
        text = words(client.get(path).text)
        assert "Unconfirmed" in text
        assert "check it in the store" in text

    log.record_written(started)
    assert "Unconfirmed" not in client.get("/").text


def test_translation_to_reject_is_not_repeated_in_the_queue(client: TestClient) -> None:
    page = client.get("/?confirm_reject=coat:body_html:it").text

    # Once formatted and once as HTML.
    assert page.count("<mark>2.2 lb</mark>") == 2


def test_markup_named_in_a_reason_is_escaped(catalogue: Catalogue, log: Log) -> None:
    translation = find(catalogue, WRONG_WEIGHT)
    assert translation is not None
    unclosed = replace(translation, value="<p><strong>Pesa 1 kg</p>")
    store = SampleStore(replace(catalogue, translations=(unclosed,)))

    page = open_page(Decisions(store, log)).get("/").text

    assert "The tag &lt;strong&gt; is never closed" in page
    assert "<strong> is never closed" not in page


def test_first_line_break_of_a_text_survives_editing(catalogue: Catalogue, log: Log) -> None:
    translation = find(catalogue, WRONG_WEIGHT)
    assert translation is not None
    changed = replace(translation, value="\nPesa 1 kg")
    store = SampleStore(replace(catalogue, translations=(changed,)))

    page = open_page(Decisions(store, log)).get("/").text

    # A browser drops one line break after the opening tag.
    assert re.search(r"<textarea [^>]*>\n\nPesa 1 kg</textarea>", page)


def test_every_item_names_both_languages(client: TestClient) -> None:
    page = client.get("/")

    assert all(re.search("English → (Italian|Dutch)", words(row)) for row in items(page))


@pytest.mark.parametrize(
    ("language", "shown", "hidden"), [("it", "Italian", "Dutch"), ("nl", "Dutch", "Italian")]
)
def test_language_tab_limits_the_queue_to_one_language(
    client: TestClient, language: str, shown: str, hidden: str
) -> None:
    everything = items(client.get("/"))
    page = client.get(f"/?language={language}")

    assert [words(row) for row in items(page)] == [
        words(row) for row in everything if f"English → {shown}" in row
    ]
    assert all(f"English → {hidden}" not in row for row in items(page))
    tabs = page.text.partition('aria-label="Languages"')[2].partition("</nav>")[0]
    current = re.findall(r'<a [^>]*aria-current="true"[^>]*>(.*?)</a>', tabs)
    assert [words(tab) for tab in current] == [f"English → {shown} {len(items(page))}"]


def test_language_tabs_link_to_each_language_and_to_all(client: TestClient) -> None:
    page = client.get("/?language=nl").text
    tabs = page.partition('aria-label="Languages"')[2].partition("</nav>")[0]

    assert re.findall('href="([^"]*)"', tabs) == ["/", "/?language=it", "/?language=nl"]


def test_unknown_language_is_refused(client: TestClient) -> None:
    assert client.get("/?language=fr").status_code == 422
    assert client.get("/?language=en").status_code == 422


def test_chosen_language_is_kept_after_each_action(
    client: TestClient, decisions: Decisions, log: Log
) -> None:
    page = client.get("/?language=it").text
    forms = page.count("<form ")
    assert page.count('<input type="hidden" name="language" value="it">') == forms > 0

    data = form(client, decisions, WRONG_WEIGHT) | {"language": "it"}
    confirm = client.post("/decisions", data=data | {"action": "reject"})
    assert confirm.url.params["language"] == "it"
    assert '<a href="/?language=it">Cancel</a>' in confirm.text

    rejected = client.post("/decisions", data=data | {"action": "reject", "confirmed": "1"})
    assert rejected.url.params["language"] == "it"

    changed = client.post("/decisions", data=data | {"action": "approve"})
    assert changed.url.params["language"] == "it"

    undo = {"csrf_token": data["csrf_token"], "language": "it", "entry_id": "1"}
    assert client.post("/undo", data=undo).url.params["language"] == "it"
    assert client.post("/undo", data=undo).url.params["language"] == "it"
    assert len(log.entries()) == 2


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("", ["High", "Medium", "Low", "None"]),
        ("risk=high", ["High"]),
        ("risk=medium&risk=none", ["Medium", "None"]),
        ("risk=low", ["Low"]),
        ("risk=high&risk=medium&risk=low&risk=none", ["High", "Medium", "Low", "None"]),
    ],
)
def test_risk_filter_shows_items_with_a_warning_of_a_chosen_level(
    catalogue: Catalogue, log: Log, query: str, expected: list[str]
) -> None:
    page = open_page(Decisions(SampleStore(one_item_per_risk(catalogue)), log)).get(f"/?{query}")

    risks = ["None", "Low", "Medium", "High"]
    numbers = re.findall(r'<article.*?value="product-(\d)"', page.text, re.DOTALL)
    shown = [risks[int(number)] for number in numbers]
    assert shown == expected
    assert ticked(page) == expected


def ticked(page: Response) -> list[str]:
    links = page.text.partition('aria-label="Risk"')[2].partition("</nav>")[0]
    return re.findall(r'aria-current="true"[^>]*>(\w+)', links)


def test_one_click_on_a_risk_level_shows_or_hides_it(client: TestClient) -> None:
    def click(page: Response, risk: str) -> Response:
        links = page.text.partition('aria-label="Risk"')[2].partition("</nav>")[0]
        match = re.search(rf'href="([^"]*)"[^>]*>{risk}', links)
        assert match is not None
        followed: Response = client.get(unescape(match[1]))
        return followed

    without_high = click(client.get("/?language=it"), "High")
    assert ticked(without_high) == ["Medium", "Low", "None"]
    assert without_high.url.params["language"] == "it"
    assert len(items(without_high)) == 1

    assert ticked(click(without_high, "High")) == ["High", "Medium", "Low", "None"]


def test_item_with_two_levels_is_counted_and_found_under_both(
    catalogue: Catalogue, log: Log
) -> None:
    translation = find(catalogue, WRONG_WEIGHT)
    assert translation is not None
    text = replace(translation.text, value="1 kg<br>")
    both = replace(translation, text=text, value="2 kg")
    store = SampleStore(replace(catalogue, translations=(both,)))
    client = open_page(Decisions(store, log))

    assert "High 1 Medium 0 Low 1 None 0" in words(client.get("/").text)
    assert len(items(client.get("/?risk=high"))) == 1
    assert len(items(client.get("/?risk=low"))) == 1
    assert len(items(client.get("/?risk=medium&risk=none"))) == 0


def one_item_per_risk(catalogue: Catalogue) -> Catalogue:
    translation = find(catalogue, WRONG_WEIGHT)
    assert translation is not None
    texts = [
        ("plain text", "plain testo"),
        ("one<br>two", "uno due"),
        ("<ul><li>one</li><li>two</li></ul>", "<ul><li>uno due</li></ul>"),
        ("Weighs 2 kg", "Pesa 3 kg"),
    ]
    return replace(
        catalogue,
        translations=tuple(
            replace(
                translation,
                text=replace(translation.text, product_id=f"product-{number}", value=original),
                value=value,
            )
            for number, (original, value) in enumerate(texts)
        ),
    )


def test_filters_count_the_items_behind_each_choice(client: TestClient) -> None:
    text = words(client.get("/?language=it&risk=none").text)

    assert "All languages 4 English → Italian 3 English → Dutch 1" in text
    assert "High 2 Medium 0 Low 0 None 1" in text


def test_language_and_risk_filters_are_combined_and_kept(
    client: TestClient, decisions: Decisions
) -> None:
    page = client.get("/?language=it&risk=high&risk=low")
    assert len(items(page)) == 2
    assert 'href="/?language=nl&amp;risk=high&amp;risk=low"' in page.text

    data: dict[str, str | list[str]] = {**form(client, decisions, WRONG_WEIGHT)}
    data |= {"language": "it", "risk": ["high", "low"], "action": "reject"}
    confirm = client.post("/decisions", data=data)
    assert confirm.url.params.get_list("risk") == ["high", "low"]
    assert '<a href="/?language=it&amp;risk=high&amp;risk=low">Cancel</a>' in confirm.text


def test_empty_result_says_whether_filters_hide_something(client: TestClient) -> None:
    assert "No translations match these filters" in words(client.get("/?risk=medium").text)


def test_unknown_risk_is_refused(client: TestClient) -> None:
    assert client.get("/?risk=extreme").status_code == 422


def test_store_problem_is_shown_without_recording_anything(
    client: TestClient, decisions: Decisions, log: Log, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = form(client, decisions, WRONG_WEIGHT) | {"action": "approve"}

    def fail(store: SampleStore, product_id: str) -> None:
        raise StoreError("translatableResource: Access denied (ACCESS_DENIED)")

    monkeypatch.setattr(SampleStore, "refresh", fail)
    response = client.post("/decisions", data=data)

    assert response.status_code == 502
    assert "translatableResource: Access denied (ACCESS_DENIED)" in response.text
    assert response.headers["Content-Security-Policy"] == POLICY
    assert log.entries() == []


def test_sync_reads_the_store_and_keeps_the_view_and_filters(decisions: Decisions) -> None:
    synced: list[bool] = []
    app = create_app(decisions, Mode.TEST, "Example store", sync=lambda: synced.append(True))
    client = TestClient(app, base_url="http://127.0.0.1")
    page = client.get("/?view=history&language=it&risk=high").text
    [sync_form] = re.findall(r'<form method="post" action="/sync".*?</form>', page, re.DOTALL)
    assert "Sync" in words(sync_form)
    data = dict(re.findall(r'name="(\w+)" value="([^"]*)"', sync_form))
    assert synced == []

    response = client.post("/sync", data=data)

    assert synced == [True]
    assert response.status_code == 200
    parameters = dict(response.url.params)
    assert parameters == {"view": "history", "synced": "1", "language": "it", "risk": "high"}
    assert message(response) == "Synced with the store"


def test_sync_without_the_page_token_reads_nothing(decisions: Decisions) -> None:
    synced: list[bool] = []
    app = create_app(decisions, Mode.TEST, "Example store", sync=lambda: synced.append(True))

    assert TestClient(app, base_url="http://127.0.0.1").post("/sync").status_code == 403
    assert synced == []


def test_failed_sync_shows_the_store_problem(decisions: Decisions) -> None:
    def fail() -> None:
        raise StoreError("translatableResources: HTTP 503")

    client = TestClient(
        create_app(decisions, Mode.TEST, "Example store", sync=fail), base_url="http://127.0.0.1"
    )
    response = client.post("/sync", data={"csrf_token": token(client)})

    assert response.status_code == 502
    assert "HTTP 503" in response.text


def test_sync_is_not_offered_without_a_store(client: TestClient) -> None:
    assert "/sync" not in client.get("/").text
    assert client.post("/sync", data={"csrf_token": token(client)}).status_code == 404


def test_history_shows_a_written_decision_once(writing: StoreDecisions) -> None:
    client = open_page(writing)
    data = form(client, writing, WRONG_WEIGHT)
    entry = writing.approve(WRONG_WEIGHT, data["fingerprint"])

    [row] = rows(client.get("/?view=history"))

    assert "Written to the store" in row
    assert f'name="entry_id" value="{entry.id}"' in row


def test_store_error_during_a_write_is_named_and_logged_as_failed(
    writing: StoreDecisions, editable: EditableStore, log: Log
) -> None:
    def refuse() -> None:
        raise StoreError("translationsRegister: Access denied (ACCESS_DENIED)")

    editable.on_write = refuse
    client = open_page(writing)
    data = form(client, writing, WRONG_WEIGHT) | {"action": "approve"}

    response = client.post("/decisions", data=data)

    assert response.status_code == 502
    assert "translationsRegister: Access denied (ACCESS_DENIED)" in response.text
    [row] = rows(client.get("/?view=history"))
    assert "Failed" in words(row.partition("</summary>")[0])
    assert "translationsRegister: Access denied (ACCESS_DENIED)" in words(row)
    assert "/undo" not in row


def test_unconfirmed_write_is_listed_on_every_page_load_when_writing(
    writing: StoreDecisions, editable: EditableStore, log: Log
) -> None:
    def interrupt() -> None:
        raise KeyboardInterrupt

    editable.on_write = interrupt
    client = open_page(writing)
    with pytest.raises(KeyboardInterrupt):
        writing.approve(WRONG_WEIGHT, form(client, writing, WRONG_WEIGHT)["fingerprint"])

    restarted = open_page(StoreDecisions(editable, log))
    for path in ("/", "/", "/?view=history"):
        assert "Unconfirmed write" in words(restarted.get(path).text)


def test_undo_of_a_dry_run_decision_when_writing_gives_the_reason(
    writing: StoreDecisions, editable: EditableStore, log: Log
) -> None:
    dry_run = Decisions(editable, log)
    client = open_page(writing, Mode.LIVE)
    data = form(client, writing, WRONG_WEIGHT)
    entry = dry_run.approve(WRONG_WEIGHT, data["fingerprint"])

    response = client.post(
        "/undo", data={"csrf_token": data["csrf_token"], "entry_id": str(entry.id)}
    )

    assert "Only decisions written to the store can be undone" in message(response)
    assert editable.writes == []


def test_outdated_reviewed_translation_shows_its_origin_and_warning(
    catalogue: Catalogue, log: Log
) -> None:
    translations = tuple(
        replace(t, source=Source.MANUAL) if t.outdated else t for t in catalogue.translations
    )
    client = open_page(Decisions(SampleStore(replace(catalogue, translations=translations)), log))

    listed = [words(item) for item in items(client.get("/?language=it")) if "Boots" in item]

    assert len(listed) == 1
    assert "Human-reviewed" in listed[0]
    assert "changed after" in listed[0]


def test_missing_text_is_a_closed_line_that_opens_to_the_original(
    catalogue: Catalogue, log: Log
) -> None:
    kept = tuple(t for t in catalogue.translations if t.key != WRONG_WEIGHT)
    pages = {("coat", Locale.IT): "https://example.com/it/products/coat"}
    changed = replace(catalogue, translations=kept, product_pages=pages)

    page = open_page(Decisions(SampleStore(changed), log)).get("/?view=missing")

    [item] = [item for item in items(page) if "Warm Coat" in item]
    line, _, details = item.partition("</summary>")
    assert '<details class="body">' in item
    assert words(line).endswith("Warm Coat Description English → Italian")
    assert "<p>Weighs 2.2 lb</p>" in details
    assert "&lt;p&gt;" in details
    assert "Show HTML" in details
    assert " checked" not in details
    assert "View in store" in item
    assert "<form" not in item
    assert 'aria-label="Risk"' not in page.text
    assert "Automatic checks" not in page.text


def test_missing_texts_are_limited_to_the_language_chosen_on_any_page(client: TestClient) -> None:
    page = client.get("/?view=missing&language=nl")

    assert len(items(page)) == 1
    assert "All languages 2 English → Italian 1 English → Dutch 1" in words(page.text)
    assert 'href="/?view=missing&amp;language=it"' in page.text
    assert 'href="/?view=missing&amp;language=nl"' in client.get("/?language=nl").text
    assert 'href="/?language=nl"' in page.text


def test_rejected_translation_is_missing_until_the_reject_is_undone(
    client: TestClient, decisions: Decisions
) -> None:
    before = len(items(client.get("/?view=missing")))

    entry = decisions.reject(WRONG_WEIGHT, form(client, decisions, WRONG_WEIGHT)["fingerprint"])
    assert len(items(client.get("/?view=missing"))) == before + 1

    decisions.undo(entry)
    assert len(items(client.get("/?view=missing"))) == before


def test_page_says_when_nothing_is_missing(catalogue: Catalogue, log: Log) -> None:
    store = SampleStore(replace(catalogue, languages=()))

    page = open_page(Decisions(store, log)).get("/?view=missing")

    assert items(page) == []
    assert "Nothing is missing" in words(page.text)


def test_markup_of_a_missing_text_is_escaped(catalogue: Catalogue, log: Log) -> None:
    texts = tuple(replace(t, value="<b>x</b><script>alert(1)</script>") for t in catalogue.texts)
    store = SampleStore(replace(catalogue, texts=texts, translations=()))

    page = open_page(Decisions(store, log)).get("/?view=missing").text

    assert "<script" not in page
    assert "&lt;script&gt;</span>alert(1)" in page
