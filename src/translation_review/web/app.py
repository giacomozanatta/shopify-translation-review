import hmac
import secrets
from collections import Counter
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from contextlib import asynccontextmanager
from datetime import datetime
from enum import Enum, StrEnum
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Form, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from translation_review.ai.check import AiResult, TextPair
from translation_review.ai.drafts import Draft, Drafter, Drafts
from translation_review.ai.results import SavedResults, average_cost
from translation_review.ai.run import Checker
from translation_review.catalogue import (
    TRANSLATION_LANGUAGES,
    Field,
    Locale,
    Source,
    TranslationKey,
)
from translation_review.checks.warnings import WarningKind
from translation_review.decisions import Decisions, TextChanged, UndoRefused
from translation_review.log import Action, DraftUse, Status
from translation_review.review import (
    NO_RESULTS,
    LogLine,
    ReviewItem,
    log_lines,
    missing,
    queue,
    review,
    review_draft,
    texts_of,
)
from translation_review.sample_data import load_ai_results
from translation_review.stores import StoreError
from translation_review.web.changes import changes
from translation_review.web.filters import (
    Filters,
    Risk,
    filters_from_form,
    filters_from_query,
    risks_of,
)
from translation_review.web.highlights import segments
from translation_review.web.preview import points_inside_tags, preview

_HERE = Path(__file__).parent
_STYLESHEET = _HERE / "static" / "page.css"
_SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; style-src 'self'; form-action 'self'; "
        "frame-ancestors 'none'; base-uri 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}
_FIELDS = {Field.TITLE: "Title", Field.DESCRIPTION: "Description"}
_LANGUAGES = {Locale.EN: "English", Locale.IT: "Italian", Locale.NL: "Dutch"}
_ORIGINS = {
    Source.AUTO_TRANSLATED: "AI-made",
    Source.MANUAL: "Human-reviewed",
    Source.UNKNOWN: "Unknown origin",
}
_STATUSES = {
    Status.LOCAL: "Saved locally",
    Status.STARTED: "Unconfirmed",
    Status.WRITTEN: "Written to the store",
    Status.FAILED: "Failed",
}
_DONE = {
    Action.APPROVE: "Approved",
    Action.EDIT: "Edited",
    Action.REJECT: "Rejected",
    Action.UNDO: "Undone",
}
_ABOUT_HTML = frozenset(
    {
        WarningKind.UNSAFE_MARKUP,
        WarningKind.MALFORMED_MARKUP,
        WarningKind.BLOCK_STRUCTURE,
        WarningKind.INLINE_STRUCTURE,
    }
)


class View(StrEnum):
    QUEUE = "queue"
    MISSING = "missing"
    HISTORY = "history"
    CHECK = "check"


_TITLES = {View.QUEUE: "To review", View.MISSING: "Missing", View.HISTORY: "History"}
_CHECK_TITLE = "Check with Claude"


class Mode(Enum):
    """What happens to the reviewer's decisions, as the page names it."""

    DEMO = "Demo"
    TEST = "Test mode"
    LIVE = "Live"


def create_app(
    decisions: Decisions,
    mode: Mode,
    store_name: str,
    sync: Callable[[], None] | None = None,
    ai_results: SavedResults | None = None,
    checker: Checker | None = None,
    drafts: Drafts | None = None,
    drafter: Drafter | None = None,
) -> FastAPI:
    """The review page.

    With a sync function, which reads the store again, the page has a button for it.
    With AI results, each item shows its own. With a checker, the page can ask for new ones.
    Drafts are shown and decided on; with a drafter, the page can ask for new ones.
    """

    @asynccontextmanager
    async def stop_checks_at_the_end(app: FastAPI) -> AsyncIterator[None]:
        yield
        if checker is not None:
            checker.stop()

    # The generated API pages load scripts from another site.
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None, lifespan=stop_checks_at_the_end)
    csrf_token = secrets.token_urlsafe()
    templates = _templates()

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    # Added last, so that it also covers the answers of the host check.
    @app.middleware("http")
    async def add_security_headers(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        response.headers.update(_SECURITY_HEADERS)
        return response

    @app.exception_handler(StarletteHTTPException)
    async def show_error(request: Request, error: StarletteHTTPException) -> PlainTextResponse:
        return PlainTextResponse(error.detail, error.status_code, error.headers)

    @app.exception_handler(StoreError)
    async def show_store_error(request: Request, error: StoreError) -> PlainTextResponse:
        return PlainTextResponse(f"The store could not be read or changed. {error}", 502)

    async def require_token(sent: Annotated[str, Form(alias="csrf_token")] = "") -> None:
        if not hmac.compare_digest(sent.encode(), csrf_token.encode()):
            raise HTTPException(
                403,
                "Nothing was changed. This page was opened before the tool was last started: "
                "go back, reload it and try again.",
            )

    def unchecked(filters: Filters) -> list[TextPair]:
        """The texts of the items these filters show that have no current result."""
        if checker is None:
            return []
        shown = queue(decisions.catalogue(), checker.results.latest())
        return [
            texts_of(item.translation)
            for item in shown
            if filters.shows(item) and not checker.is_current(item.ai_result)
        ]

    # The routes that decide are coroutines that never wait, so each request finishes before the
    # next one starts and nothing changes between a check and the log entry that depends on it.
    @app.get("/")
    async def show_page(
        request: Request,
        filters: Annotated[Filters, Depends(filters_from_query)],
        view: View = View.QUEUE,
        notice: int | None = None,
        refused: int | None = None,
        changed: str | None = None,
        confirm_reject: str | None = None,
        synced: bool = False,
        checked: str | None = None,
        drafted: str | None = None,
        discarded: str | None = None,
    ) -> HTMLResponse:
        if view is View.CHECK and checker is None:
            raise HTTPException(404, "This page needs the option --ai.")
        local = decisions.view()
        focused_key = changed or confirm_reject or checked or drafted or discarded
        saved = NO_RESULTS if ai_results is None else ai_results.latest()
        focused = None if focused_key is None else _item(decisions, _parse_key(focused_key), saved)
        written = {} if drafts is None else drafts.latest()

        def draft_of(item: ReviewItem) -> tuple[Draft, ReviewItem | None] | None:
            """The draft for an item, and what the checks say about it."""
            draft = written.get(texts_of(item.translation).digest)
            if draft is None:
                return None
            if draft.text is None or draft.text == item.translation.value:
                return draft, None
            names = local.catalogue.protected_names
            return draft, review_draft(item.translation, draft.text, names, saved)

        items = queue(local.catalogue, saved) if view is View.QUEUE else []
        absent = missing(local.catalogue) if view is View.MISSING else []
        locales = Counter(
            [item.translation.locale for item in items] + [text.locale for text in absent]
        )
        lines = log_lines(local, decisions.log)
        # A write is listed once, by its outcome.
        with_outcome = {line.entry.outcome_of for line in lines}
        unconfirmed = decisions.log.unconfirmed()
        context = {
            "csrf_token": csrf_token,
            "mode": mode.value,
            "store_name": store_name,
            "product_pages": local.catalogue.product_pages,
            "can_sync": sync is not None,
            "has_ai": ai_results is not None,
            "checker": checker,
            "run": None if checker is None else checker.run,
            "calls": len(unchecked(filters)) if view is View.CHECK else 0,
            "cost_of_a_check": average_cost(saved.values())
            or average_cost(load_ai_results().latest().values()),
            "checked": checked is not None,
            "drafted": drafted is not None,
            "discarded": discarded is not None,
            "draft_of": draft_of,
            "drafter": drafter,
            "synced": synced,
            "view": view,
            "filters": filters,
            "items": [item for item in items if item != focused and filters.shows(item)],
            "waiting": len(items),
            "missing": [text for text in absent if filters.shows_language(text.locale)],
            "tabs": [
                (
                    language,
                    filters.for_language(language),
                    locales.total() if language is None else locales[language],
                )
                for language in (None, *TRANSLATION_LANGUAGES)
            ],
            "risks": Counter(
                risk
                for item in items
                if filters.shows_language(item.translation.locale)
                for risk in risks_of(item)
            ),
            "focused": focused,
            "gone": focused_key is not None and focused is None,
            "changed": changed is not None,
            "confirming": confirm_reject is not None,
            "lines": [line for line in lines if line.entry.id not in with_outcome],
            "undoable_status": decisions.status,
            "notice": _line(lines, notice),
            "refused": _line(lines, refused),
            "unconfirmed": [line for line in lines if line.entry in unconfirmed],
        }
        return templates.TemplateResponse(request, "page.html", context)

    @app.post("/decisions", dependencies=[Depends(require_token)])
    async def decide(
        product_id: Annotated[str, Form()],
        field: Annotated[Field, Form()],
        locale: Annotated[Locale, Form()],
        fingerprint: Annotated[str, Form()],
        action: Annotated[Literal["approve", "edit", "reject"], Form()],
        filters: Annotated[Filters, Depends(filters_from_form)],
        value: Annotated[str, Form()] = "",
        confirmed: Annotated[bool, Form()] = False,
    ) -> RedirectResponse:
        key = TranslationKey(product_id, field, locale)
        try:
            if action == "approve":
                entry = decisions.approve(key, fingerprint)
            elif action == "edit":
                entry = decisions.edit(key, fingerprint, _edited_text(value))
            elif confirmed:
                entry = decisions.reject(key, fingerprint)
            else:
                decisions.require_unchanged(key, fingerprint)
                return _redirect(filters, confirm_reject=_format_key(key))
        except TextChanged:
            return _redirect(filters, changed=_format_key(key))
        return _redirect(filters, notice=entry.id)

    @app.post("/undo", dependencies=[Depends(require_token)])
    async def undo(
        entry_id: Annotated[int, Form()],
        filters: Annotated[Filters, Depends(filters_from_form)],
    ) -> RedirectResponse:
        entry = decisions.log.entry(entry_id)
        if entry is None:
            raise HTTPException(404, "There is no such decision.")
        try:
            return _redirect(filters, notice=decisions.undo(entry).id)
        except UndoRefused:
            return _redirect(filters, refused=entry.id)

    if checker is not None:

        @app.post("/ai/check", dependencies=[Depends(require_token)])
        async def check_item(
            product_id: Annotated[str, Form()],
            field: Annotated[Field, Form()],
            locale: Annotated[Locale, Form()],
            fingerprint: Annotated[str, Form()],
            filters: Annotated[Filters, Depends(filters_from_form)],
        ) -> RedirectResponse:
            key = TranslationKey(product_id, field, locale)
            try:
                texts = texts_of(decisions.require_unchanged(key, fingerprint))
            except TextChanged:
                return _redirect(filters, changed=_format_key(key))
            if not checker.is_current(checker.results.latest().get(texts.digest)):
                # In a thread, so that other pages are answered in the meantime.
                await run_in_threadpool(checker.check, texts)
            return _redirect(filters, checked=_format_key(key))

        @app.post("/ai/run", dependencies=[Depends(require_token)])
        async def check_all(
            calls: Annotated[int, Form()],
            filters: Annotated[Filters, Depends(filters_from_form)],
        ) -> RedirectResponse:
            texts = unchecked(filters)
            # Another number than the reviewer confirmed needs a new confirmation.
            if texts and len(texts) == calls:
                checker.start(texts)
            return _redirect(filters, view=View.CHECK)

        @app.post("/ai/stop", dependencies=[Depends(require_token)])
        async def stop_checking(
            filters: Annotated[Filters, Depends(filters_from_form)],
        ) -> RedirectResponse:
            checker.stop()
            return _redirect(filters, view=View.CHECK)

    if drafter is not None:

        @app.post("/ai/fix", dependencies=[Depends(require_token)])
        async def fix_item(
            product_id: Annotated[str, Form()],
            field: Annotated[Field, Form()],
            locale: Annotated[Locale, Form()],
            fingerprint: Annotated[str, Form()],
            filters: Annotated[Filters, Depends(filters_from_form)],
        ) -> RedirectResponse:
            key = TranslationKey(product_id, field, locale)
            try:
                translation = decisions.require_unchanged(key, fingerprint)
            except TextChanged:
                return _redirect(filters, changed=_format_key(key))
            names = decisions.catalogue().protected_names
            saved = NO_RESULTS if ai_results is None else ai_results.latest()
            item = review(translation, names, saved)
            if item.warnings:
                await run_in_threadpool(drafter.fix, item, names)
            return _redirect(filters, drafted=_format_key(key))

    if drafts is not None:

        @app.post("/ai/draft", dependencies=[Depends(require_token)])
        async def decide_on_draft(
            product_id: Annotated[str, Form()],
            field: Annotated[Field, Form()],
            locale: Annotated[Locale, Form()],
            fingerprint: Annotated[str, Form()],
            draft_id: Annotated[int, Form()],
            action: Annotated[Literal["approve", "edit", "discard"], Form()],
            filters: Annotated[Filters, Depends(filters_from_form)],
            value: Annotated[str, Form()] = "",
        ) -> RedirectResponse:
            key = TranslationKey(product_id, field, locale)
            try:
                translation = decisions.require_unchanged(key, fingerprint)
                draft = drafts.latest().get(texts_of(translation).digest)
                if draft is None or draft.id != draft_id or draft.text is None:
                    raise TextChanged
                if action == "discard":
                    drafts.dismiss(draft)
                    return _redirect(filters, discarded=_format_key(key))
                text = draft.text if action == "approve" else _edited_text(value)
                use = DraftUse.UNCHANGED if text == draft.text else DraftUse.CHANGED
                entry = decisions.edit(key, fingerprint, text, use)
            except TextChanged:
                return _redirect(filters, changed=_format_key(key))
            drafts.dismiss(draft)
            return _redirect(filters, notice=entry.id)

    if sync is not None:

        @app.post("/sync", dependencies=[Depends(require_token)])
        async def read_store_again(
            filters: Annotated[Filters, Depends(filters_from_form)],
            view: Annotated[View, Form()] = View.QUEUE,
        ) -> RedirectResponse:
            sync()
            return _redirect(filters, view=view, synced=1)

    @app.get("/page.css")
    async def stylesheet() -> FileResponse:
        return FileResponse(_STYLESHEET, media_type="text/css")

    return app


def _templates() -> Jinja2Templates:
    templates = Jinja2Templates(directory=_HERE / "templates")
    templates.env.trim_blocks = templates.env.lstrip_blocks = True
    templates.env.filters.update(
        segments=segments,
        preview=preview,
        changes=changes,
        local_time=_local_time,
        dollars=_dollars,
    )
    templates.env.tests["html_first"] = _is_html_first
    templates.env.globals.update(
        fields=_FIELDS,
        languages=_LANGUAGES,
        origins=_ORIGINS,
        statuses=_STATUSES,
        stylesheet_version=sha256(_STYLESHEET.read_bytes()).hexdigest()[:12],
        done=_DONE,
        ai_kinds=[WarningKind.AI_FACT, WarningKind.AI_MEANING, WarningKind.AI_UNSURE],
        description=Field.DESCRIPTION,
        all_risks=list(Risk),
        titles=_TITLES,
        check_title=_CHECK_TITLE,
    )
    return templates


def _is_html_first(item: ReviewItem) -> bool:
    """Whether a warning is about something that only the HTML shows."""
    return any(
        warning.kind in _ABOUT_HTML
        or points_inside_tags(item.translation.text.value, warning.original_spans)
        or points_inside_tags(item.translation.value, warning.translation_spans)
        for warning in item.warnings
    )


def _dollars(cost: float) -> str:
    return "less than $0.01" if cost < 0.01 else f"about ${cost:.2f}"


def _local_time(moment: datetime) -> str:
    """The time on this computer, which is also the reviewer's."""
    local = moment.astimezone()
    return f"{local.day} {local:%b %Y, %H:%M}"


def _item(
    decisions: Decisions, key: TranslationKey, ai_results: Mapping[str, AiResult]
) -> ReviewItem | None:
    translation = decisions.translation(key)
    if translation is None:
        return None
    return review(translation, decisions.catalogue().protected_names, ai_results)


def _line(lines: list[LogLine], entry_id: int | None) -> LogLine | None:
    if entry_id is None:
        return None
    for line in lines:
        if line.entry.id == entry_id:
            return line
    raise HTTPException(404, "There is no such decision.")


def _edited_text(value: str) -> str:
    if not value.strip():
        raise HTTPException(422, "An edited translation needs text. To remove it, reject it.")
    # Browsers send every line break in a form as CR LF.
    return value.replace("\r\n", "\n")


def _format_key(key: TranslationKey) -> str:
    return f"{key.product_id}:{key.field.value}:{key.locale}"


def _parse_key(text: str) -> TranslationKey:
    try:
        # A product id may contain colons itself.
        product_id, field, locale = text.rsplit(":", 2)
        return TranslationKey(product_id, Field(field), Locale(locale))
    except ValueError as error:
        raise HTTPException(404, "There is no such translation.") from error


def _redirect(filters: Filters, **parameters: str | int) -> RedirectResponse:
    return RedirectResponse(filters.url(**parameters), status_code=303)
