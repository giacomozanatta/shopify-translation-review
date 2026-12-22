import re
from collections.abc import Iterator
from dataclasses import replace
from html import unescape

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from conftest import NO_WARNINGS, WITH_SCRIPT, WRONG_WEIGHT, EditableStore, find
from translation_review.catalogue import Catalogue, Source, TranslationKey
from translation_review.decisions import Decisions, StoreDecisions
from translation_review.log import Action, Log
from translation_review.review import fingerprint
from translation_review.stores import SampleStore, StoreError
from translation_review.web.app import create_app

POLICY = (
    "default-src 'none'; style-src 'self'; form-action 'self'; "
    "frame-ancestors 'none'; base-uri 'none'"
)


def open_page(decisions: Decisions) -> TestClient:
    return TestClient(create_app(decisions, "Offline demo"), base_url="http://127.0.0.1")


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
    return re.findall(r"<tr>.*?</tr>", page.text.partition("<tbody>")[2], re.DOTALL)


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
        client.get("/?view=log"),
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
    for path in ("/", "/?view=log"):
        page = client.get(path).text
        assert re.findall(r"<link [^>]*>", page) == ['<link rel="stylesheet" href="/page.css">']
        assert not re.search(r"<[^>]*\sstyle=|<style|<img|(?:src|href|action)=\"(?!/)", page)

    stylesheet = client.get("/page.css")
    assert stylesheet.headers["Content-Type"].startswith("text/css")
    assert ":focus-visible" in stylesheet.text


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


def test_page_states_its_mode_and_the_limits_of_the_checks(client: TestClient) -> None:
    for path in ("/", "/?view=log"):
        text = words(client.get(path).text)
        assert "Offline demo" in text
        assert "compare quantities, not what they refer to, and do not judge meaning" in text


@pytest.mark.parametrize(
    ("action", "value", "expected"),
    [
        ("approve", None, "<p>Pesa 2,2 kg</p>"),
        ("edit", "<p>Pesa 1 kg</p>", "<p>Pesa 1 kg</p>"),
    ],
)
def test_approve_and_edit_show_what_would_be_written(
    client: TestClient,
    decisions: Decisions,
    log: Log,
    action: str,
    value: str | None,
    expected: str,
) -> None:
    data = form(client, decisions, WRONG_WEIGHT) | {"action": action}
    if value is not None:
        data["value"] = value

    response = client.post("/decisions", data=data, follow_redirects=False)

    [entry] = log.entries()
    assert entry.change.after is not None
    assert entry.change.after.value == expected
    assert response.status_code == 303
    assert response.headers["Location"] == f"/?notice={entry.id}"
    notice = words(client.get(response.headers["Location"]).text.partition("<article")[0])
    assert "would be written" in notice
    assert expected in notice
    assert "human-reviewed" in notice


def test_reject_asks_for_confirmation_first(
    client: TestClient, decisions: Decisions, log: Log
) -> None:
    data = form(client, decisions, WRONG_WEIGHT) | {"action": "reject"}

    response = client.post("/decisions", data=data)

    assert log.entries() == []
    assert response.url.params["confirm_reject"] == "coat:body_html:it"
    text = words(response.text)
    assert "Automatic translation may add this text again" in text
    assert "edit the translation instead" in text
    assert 'name="confirmed" value="1"' in response.text


def test_confirmed_reject_shows_that_the_translation_would_be_removed(
    client: TestClient, decisions: Decisions, log: Log
) -> None:
    data = form(client, decisions, WRONG_WEIGHT) | {"action": "reject", "confirmed": "1"}

    response = client.post("/decisions", data=data)

    [entry] = log.entries()
    assert entry.change.action is Action.REJECT
    assert response.url.params["notice"] == str(entry.id)
    assert "would be removed" in words(response.text)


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
    assert "The text changed" in words(response.text)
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
    assert "no longer has a translation" in words(response.text)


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


def test_undo_shows_what_would_be_restored(
    client: TestClient, decisions: Decisions, log: Log
) -> None:
    data = form(client, decisions, WRONG_WEIGHT)
    entry = decisions.edit(WRONG_WEIGHT, data["fingerprint"], "<p>Pesa 1 kg</p>")

    response = client.post(
        "/undo", data={"csrf_token": data["csrf_token"], "entry_id": str(entry.id)}
    )

    assert response.url.params["notice"] == str(log.entries()[-1].id)
    notice = words(response.text.partition("<article")[0])
    assert "<p>Pesa 2,2 kg</p>" in notice
    assert "AI-made" in notice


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
    assert "changed since" in words(response.text)


def test_unknown_entries_and_translations_are_not_found(client: TestClient) -> None:
    data = {"csrf_token": token(client), "entry_id": "99"}

    assert client.post("/undo", data=data).status_code == 404
    assert client.get("/?notice=99").status_code == 404
    assert client.get("/?refused=99").status_code == 404
    assert client.get("/?changed=nonsense").status_code == 404


def test_log_lists_newest_first_and_offers_undo_only_where_possible(
    decisions: Decisions, catalogue: Catalogue, log: Log
) -> None:
    for text in ("first", "second"):
        translation = find(decisions.catalogue(), WRONG_WEIGHT)
        assert translation is not None
        decisions.edit(WRONG_WEIGHT, fingerprint(translation), text)

    restarted = open_page(Decisions(SampleStore(catalogue), log))
    newest, oldest = rows(restarted.get("/?view=log"))

    assert "second" in newest
    assert 'action="/undo"' in newest
    assert 'name="entry_id" value="2"' in newest
    assert "second" not in oldest
    assert 'action="/undo"' not in oldest


def test_decision_on_an_original_that_changed_stays_in_the_log_without_undo(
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

    page = open_page(Decisions(SampleStore(changed), log)).get("/?view=log")

    assert len(rows(page)) == 2
    assert 'action="/undo"' not in page.text


def test_queue_and_log_link_to_each_other(client: TestClient) -> None:
    assert 'href="/?view=log"' in client.get("/").text
    assert 'href="/"' in client.get("/?view=log").text


def test_unconfirmed_write_is_shown_on_every_view(
    client: TestClient, decisions: Decisions, log: Log
) -> None:
    approved = decisions.approve(WITH_SCRIPT, form(client, decisions, WITH_SCRIPT)["fingerprint"])
    assert "Unconfirmed" not in client.get("/").text
    started = log.record_started(approved.change)

    for path in ("/", "/?view=log"):
        text = words(client.get(path).text)
        assert "Unconfirmed" in text
        assert "check it in the store" in text

    log.record_written(started)
    assert "Unconfirmed" not in client.get("/").text


def test_translation_to_reject_is_not_repeated_in_the_queue(client: TestClient) -> None:
    page = client.get("/?confirm_reject=coat:body_html:it").text

    assert page.count("<mark>2.2 lb</mark>") == 1


def test_markup_named_in_a_reason_is_escaped(catalogue: Catalogue, log: Log) -> None:
    translation = find(catalogue, WRONG_WEIGHT)
    assert translation is not None
    unclosed = replace(translation, value="<p><strong>Pesa 1 kg</p>")
    store = SampleStore(replace(catalogue, translations=(unclosed,)))

    page = open_page(Decisions(store, log)).get("/").text

    assert "The tag &lt;strong&gt; is never closed" in page
    assert "<strong>" not in page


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
    app = create_app(decisions, "Dry run", sync=lambda: synced.append(True))
    client = TestClient(app, base_url="http://127.0.0.1")
    page = client.get("/?view=log&language=it&risk=high").text
    [sync_form] = re.findall(r'<form method="post" action="/sync".*?</form>', page, re.DOTALL)
    assert "Sync" in words(sync_form)
    data = dict(re.findall(r'name="(\w+)" value="([^"]*)"', sync_form))
    assert synced == []

    response = client.post("/sync", data=data)

    assert synced == [True]
    assert response.status_code == 200
    parameters = dict(response.url.params)
    assert parameters == {"view": "log", "synced": "1", "language": "it", "risk": "high"}
    assert "The store was read again" in words(response.text)


def test_sync_without_the_page_token_reads_nothing(decisions: Decisions) -> None:
    synced: list[bool] = []
    app = create_app(decisions, "Dry run", sync=lambda: synced.append(True))

    assert TestClient(app, base_url="http://127.0.0.1").post("/sync").status_code == 403
    assert synced == []


def test_failed_sync_shows_the_store_problem(decisions: Decisions) -> None:
    def fail() -> None:
        raise StoreError("translatableResources: HTTP 503")

    client = TestClient(create_app(decisions, "Dry run", sync=fail), base_url="http://127.0.0.1")
    response = client.post("/sync", data={"csrf_token": token(client)})

    assert response.status_code == 502
    assert "HTTP 503" in response.text


def test_sync_is_not_offered_without_a_store(client: TestClient) -> None:
    assert "/sync" not in client.get("/").text
    assert client.post("/sync", data={"csrf_token": token(client)}).status_code == 404


@pytest.mark.parametrize(
    ("action", "said"),
    [
        ("approve", "this was written: <p>Pesa 2,2 kg</p> Origin: human-reviewed"),
        ("edit", "this was written: <p>Pesa 1 kg</p> Origin: human-reviewed"),
        ("reject", "was removed from the store"),
    ],
)
def test_page_confirms_what_was_written_and_offers_undo(
    writing: StoreDecisions, log: Log, action: str, said: str
) -> None:
    client = open_page(writing)
    data = form(client, writing, WRONG_WEIGHT)
    data |= {"action": action, "value": "<p>Pesa 1 kg</p>", "confirmed": "1"}

    response = client.post("/decisions", data=data)

    written = log.entries()[-1]
    assert response.url.params["notice"] == str(written.id)
    notice = response.text.partition("<article")[0]
    assert said in words(notice)
    assert "Nothing was written" not in words(notice)
    assert f'name="entry_id" value="{written.id}"' in notice

    undone = client.post(
        "/undo", data={"csrf_token": data["csrf_token"], "entry_id": str(written.id)}
    )
    assert "this was written: <p>Pesa 2,2 kg</p> Origin: AI-made" in words(undone.text)


def test_log_shows_a_written_decision_once(writing: StoreDecisions) -> None:
    client = open_page(writing)
    data = form(client, writing, WRONG_WEIGHT)
    entry = writing.approve(WRONG_WEIGHT, data["fingerprint"])

    [row] = rows(client.get("/?view=log"))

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
    [row] = rows(client.get("/?view=log"))
    assert "Write failed: translationsRegister: Access denied (ACCESS_DENIED)" in words(row)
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
    for path in ("/", "/", "/?view=log"):
        assert "Unconfirmed write" in words(restarted.get(path).text)


def test_undo_of_a_dry_run_decision_when_writing_gives_the_reason(
    writing: StoreDecisions, editable: EditableStore, log: Log
) -> None:
    dry_run = Decisions(editable, log)
    client = open_page(writing)
    data = form(client, writing, WRONG_WEIGHT)
    entry = dry_run.approve(WRONG_WEIGHT, data["fingerprint"])

    response = client.post(
        "/undo", data={"csrf_token": data["csrf_token"], "entry_id": str(entry.id)}
    )

    assert "Only decisions written to the store can be undone here" in words(response.text)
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
    assert "human-reviewed" in listed[0]
    assert "changed after" in listed[0]
