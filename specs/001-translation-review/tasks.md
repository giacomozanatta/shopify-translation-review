---

description: "Task list for Translation Review"
---

# Tasks: Translation Review

**Input**: Design documents from `specs/001-translation-review/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md

**Tests**: Required by the constitution (IV. Test-First). In every phase the test tasks come
first and must be seen failing before the implementation tasks start. No test uses the network,
a store or a key.

**Organization**: Phases follow the seven pull requests in plan.md, in the order set there; each phase ends
with the project working and publishable. Story labels map tasks to the user stories in spec.md.
Checks serve the queue (US1); the evaluation is US6.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: US1 to US6, as in spec.md
- Paths are relative to the repository root

## Conventions for every task

- No reference to specs, requirements, tasks or phases in code, tests, comments or names.
- Test names describe behaviour, e.g. `test_converted_weight_within_tolerance_gives_no_warning`.
- Every README change follows [readme-guide.md](readme-guide.md), which wins over any README wording
  here. Its Style section also applies to commit messages and pull request descriptions.
- Full type hints; `mypy --strict` and `ruff` clean; `scripts/check.sh` green before the pull
  request is opened.

---

## Phase 1: Project setup and CI (PR 1)

**Purpose**: An empty but complete, checked and publishable project.

- [X] T001 Create `pyproject.toml`: project `translation-review`, `requires-python = ">=3.12"`, src layout with package `translation_review`, runtime dependencies `fastapi`, `uvicorn`, `jinja2`, `python-multipart`, `httpx`; dev group `pytest`, `pytest-cov`, `ruff`, `mypy`; script `translation-review = "translation_review.cli:main"`; ruff lint and format settings, `[tool.mypy] strict = true`, pytest `testpaths = ["tests"]` and coverage of `translation_review`
- [X] T002 Run `uv lock` to create `uv.lock`; then, in a scratch copy of the project outside the repository, alter one hash in `uv.lock` and confirm `uv sync --locked` refuses to install (research.md, R12). If it installs anyway, stop and report to the project owner
- [X] T003 [P] Create `.env.example` with `SHOPIFY_STORE=example-store.myshopify.com`, `SHOPIFY_CLIENT_ID=fake-client-id`, `SHOPIFY_CLIENT_SECRET=fake-client-secret`, `TRANSLATION_REVIEW_ALLOWED_STORE=example-store.myshopify.com`
- [X] T004 [P] Create `LICENSE` with the MIT text and the copyright line "Copyright (c) 2026 translation-review contributors" (no personal names)
- [X] T005 Write `tests/test_cli.py::test_help_lists_the_program_and_exits_cleanly` calling `main(["--help"])`; see it fail
- [X] T006 Create `src/translation_review/__init__.py` and `src/translation_review/cli.py` with `main(argv: Sequence[str] | None = None) -> int` built on `argparse` and no subcommands yet
- [X] T007 Create `scripts/check.sh` (executable, `set -euo pipefail`): `uv sync --locked`, `uv run ruff check`, `uv run ruff format --check`, `uv run mypy --strict src tests`, `uv run pytest --cov`, pip-audit as in research.md R12 (`uv export --locked --format requirements.txt --no-emit-project` to a temporary file, then `uvx pip-audit@2.10.1 -r <file> --require-hashes --disable-pip`), `gitleaks git`; exit 1 with "gitleaks is not installed: see https://github.com/gitleaks/gitleaks" when `gitleaks` is missing, and exit 1 when its version is not the one in `scripts/gitleaks.env`. Leave a clearly separated place for the evaluation step added in T032
- [X] T008 Create `.github/workflows/ci.yml`: on `push` and `pull_request`; `permissions: contents: read`; `actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1` (v7.0.1) with `fetch-depth: 0` and `persist-credentials: false`; `astral-sh/setup-uv@36300bab3f61b84e19f32b6bd26b7897f3c7e951` (v10.4.2); the same steps as `scripts/check.sh`, including `gitleaks git` on the full history, after `scripts/install-gitleaks.sh` has downloaded the version in `scripts/gitleaks.env` and verified its checksum (research.md, R11); prove on a local throwaway branch, never pushed, that a fake secret removed in a second commit is still found; each pinned action followed by a `# vX.Y.Z` comment; no secrets
- [X] T009 Create `README.md`: problem, demo video placeholder, CI badge, known limits (quantities compared not what they refer to; meaning not judged; equal values not counted), how it was built, licence. Short
- [X] T010 Run `scripts/check.sh` locally (install gitleaks first if needed), push the branch, confirm CI is green, open the pull request

**Checkpoint**: CI green; `translation-review --help` works.

---

## Phase 2: Quantities, numbers and sizes, with evaluation (PR 2a)

**Goal**: The first checks and an honest evaluation of them on planted errors.

**Independent test**: `uv run translation-review evaluate` lists every labelled error as caught
or missed, with the material swap and wrong meaning missed and no false alarm on correct
conversions or the reordered translation.

### Tests (write first, see them fail)

- [X] T011 [P] [US1] `tests/checks/test_numbers.py`: English "1.5" is 1.5 with no other reading; Italian and Dutch "1,5" is 1.5; English "1,500" is 1500 with other reading 1.5; Italian "1.500" is 1500 with other reading 1.5; Italian "1.5" has no usual reading and other reading 1.5; values are `Decimal`
- [X] T012 [P] [US1] `tests/checks/test_units.py`: exact normalisation to gram, millimetre and °C (1 lb = 453.59237 g, 1 oz = 28.349523125 g, 1 in = 25.4 mm, 1 ft = 304.8 mm, °C = (°F − 32) × 5 / 9)
- [X] T013 [P] [US1] `tests/checks/test_quantities.py`: extraction keeps the words and offsets as written; "in" after a number is inches only in English; numbers inside size labels are not quantities; "2.2 lb" vs "1 kg" gives no warning; "2.2 lb" vs "2.2 kg" gives `QUANTITY_MISMATCH` whose reason names both; quantities in a different order give no warning; "1 kg (2.2 lb)" against "2.2 lb" gives no warning; 30 °C vs 86 °F gives none; amounts 2% apart give none and just over 2% give a mismatch; temperatures 1 °C apart give none; percentages and plain numbers must be equal; English "1.500" vs Italian "1.500" gives `AMBIGUOUS_NUMBER`; English "1,500" vs Italian "1.500" gives none; a missing number gives a mismatch; quantities in HTML attributes are ignored
- [X] T014 [P] [US1] `tests/checks/test_sizes.py`: "EU 42" vs "IT 46" gives `SIZE_CHANGED`; "M" unchanged gives none; "2 m" is not a size; an added "XL" gives `SIZE_CHANGED`
- [X] T015 [P] [US1] `tests/checks/test_tags.py`, testing the tokenizer on its own: valid markup gives start tags with attributes, end tags and text with offsets into the raw string; a missing `>` (`<p class="x"` at the end, `<b text`) gives a `Malformed` token; an unclosed quote (`<a href="x>`) gives a `Malformed` token; comments are their own tokens and their content is not text; void tags (`<br>`, `<br/>`, `<img src="a">`) are start tags that expect no end tag; `<` used as plain text ("size < 40", "<40") stays text; attribute values are unescaped; visible text joins text tokens and maps offsets back
- [X] T016 [P] [US6] `tests/test_sample_data.py`: the shipped file loads; `source` defaults to `AUTO_TRANSLATED`; an unknown field, locale, source or label is rejected with an error naming the product; `updated_en` replaces the original and marks its translations outdated; omitted locales are missing translations
- [X] T017 [P] [US6] `tests/test_evaluation.py` on small hand-built catalogues: a labelled kind with a matching warning is caught; without one it is missed; `MATERIAL_SWAP` and `MEANING` are always missed; a warning of a kind not labelled on that translation is a false alarm; every label appears exactly once in the result; the baseline comparison fails when caught is lower or false alarms higher, and passes otherwise
- [X] T018 [P] [US6] `tests/test_cli.py`: `evaluate` prints caught, missed and false alarms with totals; `evaluate --baseline` exits 1 when the result is worse than the file and 0 otherwise

### Implementation

- [X] T019 [P] [US1] `src/translation_review/catalogue.py`: `Source` as a `StrEnum` with values exactly `AUTO_TRANSLATED`, `MANUAL`, `UNKNOWN` (the single mapping to the store); `Field` (`TITLE` = `title`, `DESCRIPTION` = `body_html`, title first); `Locale` (`en`, `it`, `nl`); frozen dataclasses `ProductText`, `Translation`, `TranslationKey`, `Catalogue` as in data-model.md
- [X] T020 [P] [US1] `src/translation_review/checks/warnings.py`: `Severity` ordered `LOW` < `MEDIUM` < `HIGH`; `WarningKind` with every kind of data-model.md and its severity as a property; `Span(start, end, text)`; `Warning(kind, reason, original_spans, translation_spans)`
- [X] T021 [US1] `src/translation_review/checks/tags.py`: the `re`-based tokenizer of research.md R9 (never repairs or guesses) and the visible-text function with offset mapping. If the module goes past about 150 lines, stop and tell the project owner
- [X] T022 [P] [US1] `src/translation_review/checks/numbers.py`: usual and other readings per locale; grouping separators must be followed by groups of exactly three digits
- [X] T023 [P] [US1] `src/translation_review/checks/units.py`: unit table and normalisation with exact `Decimal` factors
- [X] T024 [US1] `src/translation_review/checks/quantities.py`: `extract_quantities(text, locale) -> list[Quantity]` and `compare_quantities(original, translation) -> list[Warning]` as separate functions; tolerance 2% of the larger amount, 1 °C for temperature, exact for percentages and plain numbers; ambiguous only when a match needs an other reading
- [X] T025 [P] [US1] `src/translation_review/checks/sizes.py`: letter sizes `XXS XS S M L XL XXL 3XL` as whole uppercase words not preceded by a number, labelled sizes `(US|UK|EU|IT) ?\d{1,2}(?:[.,]5)?`, compared as sets
- [X] T026 [US1] `src/translation_review/checks/__init__.py`: `check_translation(translation, protected_names) -> tuple[Warning, ...]` running the quantity and size checks
- [X] T027 [US6] `src/translation_review/sample_data/__init__.py`: load and validate `products.json` into a `Catalogue` per contracts/sample-data.md, raising `SampleDataError` that names the product
- [X] T028 [US6] `src/translation_review/sample_data/products.json`: fictional clothing products and labels for wrong and correct conversions in several units, the reordered translation, an ambiguous number, a changed size, a material swap (`MATERIAL_SWAP`) and a wrong meaning (`MEANING`); `protected_names` with the fictional brands
- [X] T029 [US6] `src/translation_review/evaluation.py`: `evaluate(catalogue) -> EvaluationResult`, baseline comparison, plain-text report listing every labelled error
- [X] T030 [US6] Add `evaluate [--baseline PATH]` to `src/translation_review/cli.py`
- [X] T031 [US6] Run the evaluation, confirm the material swap and the wrong meaning are missed and the only false alarms are those of the known "2 in 1" case, then write `evaluation/baseline.json` (`{"caught": n, "false_alarms": m}`) from that run
- [X] T032 [US6] Add the evaluation step to `scripts/check.sh` and `.github/workflows/ci.yml`
- [X] T033 [US6] README: bring the whole file in line with readme-guide.md, with the Evaluation numbers from the run and a draft opening sentence for the project owner to rewrite; no demo placeholder
- [X] T034 Run `scripts/check.sh`, push, confirm CI green, open the pull request

**Checkpoint**: evaluation runs in CI against the baseline.

---

## Phase 3: All other checks (PR 2b)

**Goal**: Every check of the spec, on the full sample file.

**Independent test**: the same evaluation criteria hold on the full sample file; the moved `<b>`
and the omitted `</p>` give no warning.

### Tests (write first, see them fail)

- [X] T035 [P] [US1] `tests/checks/test_names.py`: a protected name changed or missing gives `NAME_ALTERED`; case matters; a name inside a longer word does not count
- [X] T036 [P] [US1] `tests/checks/test_structure.py`: an added `<script>`, an added `onclick` attribute, an added link and a changed `href` each give `UNSAFE_MARKUP`; a malformed tag, a stray end tag, tags closed in the wrong order and an unclosed `<strong>` give `MALFORMED_MARKUP`; an omitted `</p>` or `</li>` gives nothing; a missing or added `p`, `li`, `ul`, `ol`, `h1`–`h6` or `table` gives `BLOCK_STRUCTURE`; a missing `br` gives `INLINE_STRUCTURE` with the reason "A line break is missing after the first paragraph"; a missing `<b>` gives `INLINE_STRUCTURE`; a moved `<b>` gives nothing; an added `div` or `img` gives nothing; text differences alone give nothing; the reasons for an added `<script>` and an added link name the element and where it is (for example "A script was added in the second paragraph")
- [X] T037 [P] [US1] `tests/checks/test_placeholders.py`: `{{ size }}` and `{count}` missing, changed or added give `PLACEHOLDER_CHANGED`; unchanged in another position give nothing
- [X] T038 [P] [US1] `tests/checks/test_basic.py`: empty or whitespace-only gives `EMPTY` and no other warning; identical text gives `IDENTICAL` except for titles and texts that are only a protected name; length under half or over twice gives `UNUSUAL_LENGTH` only when the original has at least 20 visible characters; an outdated translation gives `OUTDATED`

### Implementation

- [X] T039 [P] [US1] `src/translation_review/checks/names.py`
- [X] T040 [P] [US1] `src/translation_review/checks/structure.py`: comparison of research.md R9 with `difflib.SequenceMatcher` for locations and ordinal words ("first", "second", …) in reasons
- [X] T041 [P] [US1] `src/translation_review/checks/placeholders.py`
- [X] T042 [P] [US1] `src/translation_review/checks/basic.py`: empty, identical, length, outdated
- [X] T043 [US1] Wire every check into `check_translation` in `src/translation_review/checks/__init__.py`, with empty short-circuiting the rest
- [X] T044 [US6] Complete `src/translation_review/sample_data/products.json` to the full content of contracts/sample-data.md: 10 products, about a third with errors; altered name; changed placeholder; one structure case per level (unclosed `<strong>`, missing list item, missing `<br>`); a moved `<b>` with omitted `</p>` and no structure label; a harmless added link to `https://example.com/` and a `<script>/* sample */</script>`, both labelled `UNSAFE_MARKUP`; missing, outdated (via `updated_en`), `UNKNOWN`, `MANUAL` and outdated `MANUAL` entries
- [X] T045 [US6] Rerun the evaluation, check the same criteria, raise `evaluation/baseline.json`, update Evaluation, Checks and Known limits in the README
- [X] T046 Run `scripts/check.sh`, push, confirm CI green, open the pull request

**Checkpoint**: all checks done and measured.

---

## Phase 4: Offline demo with queue, decisions, log and undo (PR 3)

**Goal**: US1, US2 (dry run) and US3, end to end with sample data.

**Independent test**: from a fresh clone, `uv run translation-review demo` opens the queue;
approve, edit, reject (after the warning) and undo work and survive a restart.

### Tests (write first, see them fail)

- [X] T047 [P] [US1] `tests/test_review.py`: the queue holds only `AUTO_TRANSLATED` translations; ordered by highest severity, then warning count, then product position, field, locale; items without warnings last; `MANUAL` never appears; the fingerprint changes when the original, the translation or the source changes
- [X] T048 [P] [US2] `tests/test_log.py`: an UPDATE or DELETE on `log_entries` is aborted by the database; `LOCAL` entries record "`product_id`, `field`, `locale`, `action`, `previous_value`, `new_value`, `source_before`, `source_after`, `created_at`"; a `STARTED` entry without outcome is listed as unconfirmed and stops being listed once a `WRITTEN` or `FAILED` entry has `outcome_of` pointing at it; `outcome_of` is UNIQUE; entries survive reopening the file
- [X] T049 [P] [US2] `tests/test_decisions.py` (dry run on a sample store): approve logs `LOCAL` with `source_after = MANUAL` and `new_value = previous_value`; edit logs the new text with `MANUAL`; reject logs NULL `new_value` and `source_after` and the text then counts as missing; approving an outdated translation makes it no longer outdated; a stale fingerprint refuses the decision and logs nothing; undo of a `LOCAL` entry restores the previous text and source as a new entry; undo is refused when the current value or source differs from the entry's state after, and nothing is logged; undo of a reject restores the translation
- [X] T050 [P] [US2] `tests/test_config.py`: the write guard refuses when `--write` is absent, when `TRANSLATION_REVIEW_ALLOWED_STORE` is unset, and when `SHOPIFY_STORE` differs from it; accepts only an exact match
- [X] T051 [P] [US1] `tests/test_web.py` using `TestClient(app, base_url="http://127.0.0.1")`: a request with `Host: attacker.example` gets 400; a POST without or with a wrong `csrf_token` gets 403 and changes nothing; every response carries `Content-Security-Policy: default-src 'none'; style-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'`, `X-Content-Type-Options: nosniff` and `Referrer-Policy: no-referrer`; a translation containing `<script>` appears escaped in the HTML; the page contains no `<script`, no `style` attribute, no `<style>` element and no external URL of its own, and links only `/page.css`; `GET /page.css` returns `text/css`; each warning shows its risk level as a word (High, Medium, Low), not only as a class; the word "correct" does not appear; an item without warnings shows "No warnings found"; the limits statement is present; highlights use `<mark>`
- [X] T052 [P] [US2] `tests/test_web.py`: reject without `confirmed=1` redirects to the confirm view, which shows the warning about automatic translation and suggests editing; approve, edit and confirmed reject redirect to a notice showing what would be written; a stale fingerprint redirects to the "text changed" message with fresh warnings; undo redirects to a notice, or to the refusal reason
- [X] T053 [P] [US3] `tests/test_cli.py`: `demo --write` is rejected; `demo` builds the app on the sample store without reading any store variable; the server is started with host `127.0.0.1` (server start injected and recorded, nothing listens)

- [X] T101 [P] [US2] `tests/test_web.py`: `?view=log` shows entries newest first, with an undo button only on undoable entries, and still does after a restart

### Implementation

- [X] T054 [P] [US1] `src/translation_review/review.py`: `ReviewItem`, queue view, risk order, fingerprint (SHA-256 over original, translation value or empty marker, and source)
- [X] T055 [P] [US2] `src/translation_review/log.py`: schema of data-model.md (all four statuses, `outcome_of` UNIQUE, `undoes`, `error`), triggers aborting UPDATE and DELETE, append functions, unconfirmed-write query, and `replay(catalogue, log) -> Catalogue` applying `LOCAL` entries in id order to any catalogue, whatever store it came from
- [X] T056 [US2] `src/translation_review/stores.py`: `SampleStore` reading the sample catalogue; the dry-run view is `replay(store catalogue, log)`, not built into the store
- [X] T057 [US2] `src/translation_review/decisions.py`: approve, edit, reject, undo in dry run with the fingerprint check and the undo condition of data-model.md
- [X] T058 [P] [US2] `src/translation_review/config.py`: environment reading and the write guard
- [X] T059 [US1] `src/translation_review/web/app.py`: `create_app(...)` with `TrustedHostMiddleware(allowed_hosts=["127.0.0.1", "localhost"])`, a security-headers middleware, a per-process CSRF token compared with `hmac.compare_digest`, routes of contracts/http.md including `GET /page.css`
- [X] T060 [US1] `src/translation_review/web/templates/page.html` and `src/translation_review/web/static/page.css`: queue as a clear table with original and translation side by side, risk level as a text label plus colour, `<mark>` highlights, visible focus outline; mode banner, limits statement, unconfirmed writes, notices, confirm-reject view; store text only as escaped segments; no scripts, no inline styles, no framework, no external resources
- [X] T102 [US2] Log view in `src/translation_review/review.py`, `src/translation_review/web/app.py` and `src/translation_review/web/templates/page.html`, with navigation between queue and log
- [X] T061 [US3] Add `demo [--port N]` to `src/translation_review/cli.py`, serving on `127.0.0.1` with `var/demo.sqlite3`; add `var/` to `.gitignore` so any local state there stays out, not only SQLite files
- [X] T062 [US3] README: Quick start with `uv run translation-review demo`, and Security (protected: loopback only, Host check, CSRF, escaped text, CSP, dry run, allowed store; not protected: no login, anyone using this computer can use the page, local use only)
- [X] T063 [US3] From a fresh clone in a temporary directory, start the demo with at most 3 commands, decide on the riskiest item, restart and confirm the log; note the commands and results in the pull request. The 30-second timing (SC-001) is measured by the project owner during review
- [X] T064 Run `scripts/check.sh`, push, confirm CI green, open the pull request

**Checkpoint**: the offline demo is usable.

---

## Phase 6: Shopify read and sample data loading (PR 5)

**Goal**: US1 against the development store, in dry run, and the sample data in the store.

**Independent test**: `verify-store` passes on the development store, `sample load --write`
then `serve` shows the same queue as the demo, `sample reset --write` removes only tagged
products.

### Tests (write first, see them fail; recorded responses in `tests/shopify/responses/`)

- [X] T071 [P] [US1] `tests/shopify/test_client.py`: the client credentials request posts `client_id`, `client_secret`, `grant_type=client_credentials` and keeps the token in memory; an expired token is requested again; GraphQL requests go to `/admin/api/2027-01/graphql.json` with `X-Shopify-Access-Token`; pagination follows `pageInfo` until `hasNextPage` is false; `THROTTLED` waits as `throttleStatus` requires (at least 1 s, using an injected sleep) and retries a query at most 5 times; a mutation is never retried; top-level `errors`, a non-200 status and `userErrors` raise `StoreError` with the operation, code, field and message
- [X] T072 [P] [US1] `tests/shopify/test_scopes.py`: granted scopes within `write_products`, `write_translations`, `read_locales`, `read_products`, `read_translations` are accepted; any other granted scope stops with an explanation naming it
- [X] T073 [P] [US1] `tests/shopify/test_secrets.py`: with a recognisable fake token and secret, every failure path (HTTP error, top-level `errors`, `userErrors`, throttling exhausted, token request refused) produces exception text, error pages and captured log records that contain neither value nor any request header
- [X] T074 [P] [US1] `tests/shopify/test_store_read.py`: a `translatableResources` page becomes a `Catalogue` with titles, descriptions, digests, `it` and `nl` translations, `source` (`AUTO_TRANSLATED`, `MANUAL`, `UNKNOWN`) and `outdated`; keys other than `title` and `body_html` are ignored
- [X] T075 [P] [US1] `tests/shopify/test_verify.py`: an enum differing from `Source` exits 1 printing both lists and sends no mutation; otherwise the three read-back checks run on a throwaway product tagged `translation-review-demo`, each reported pass or fail, and the product is deleted even when a check fails
- [X] T076 [P] [US1] `tests/shopify/test_sample_loader.py`: without `--write` it prints the plan and sends no mutation; missing `it` or `nl` in `shopLocales` exits 3 with the steps to enable them; existing products are matched by exact tag and handle and updated, others created with `status: DRAFT` and the tag; translations are registered with each entry's source and current digest; `updated_en` is applied after all translations; descriptions that read back differently are reported; reset deletes only products whose `tags` contain exactly `translation-review-demo`
- [X] T077 [P] [US1] `tests/test_cli.py`: store commands exit 2 naming a missing variable; `sample load --write`, `sample reset --write` and `verify-store --write` are refused by the write guard before any request; `serve` without `--write` never sends a mutation and starts the server with host `127.0.0.1`
- [X] T078 [P] [US2] `tests/test_decisions.py` (dry run on a recorded store): local decisions are replayed on the store catalogue, so an approved item leaves the queue; the change check re-reads the product from the store and refuses when it changed; no mutation is sent

### Implementation

- [X] T079 [US1] `src/translation_review/shopify/client.py`: `SHOPIFY_API_VERSION = "2027-01"`, token grant, transport, throttling, pagination, `StoreError` without request data, granted-scope check
- [X] T080 [US1] `src/translation_review/shopify/operations.py`: GraphQL documents of contracts/shopify.md and response parsing
- [X] T081 [US1] `src/translation_review/shopify/verify.py` and `verify-store --write` in `src/translation_review/cli.py`
- [X] T082 [US1] The project owner runs `uv run --env-file .env translation-review verify-store --write` on the development store. If any check fails, stop and report with the output (plan, Stop conditions)
- [X] T083 [US1] Add the `TranslationStore` protocol to `src/translation_review/stores.py` (read side: catalogue and one product), now that two implementations exist; make `SampleStore` satisfy it and make `src/translation_review/decisions.py` and the web layer depend on the protocol instead of `SampleStore`
- [X] T084 [US1] `src/translation_review/shopify/store.py`: `ShopifyStore` read side
- [X] T085 [US1] `src/translation_review/shopify/sample_loader.py` and `sample load` and `sample reset` in `src/translation_review/cli.py`
- [X] T086 [US1] `serve [--port N]` (dry run) in `src/translation_review/cli.py` with `var/<store-handle>.sqlite3`, showing `replay(store catalogue, log)`
- [X] T087 [US1] README: Connecting a store and Status as in readme-guide.md, plus what the guide does not list: translations of unknown origin are not listed yet, the dev store is created from the Dev Dashboard, Italian and Dutch are enabled, `.env` comes from `.env.example`
- [ ] T088 [US1] On the development store: `sample load --write`, `serve`, compare with the demo queue, `sample reset --write`; note the results in the pull request
- [X] T104 [US2] `src/translation_review/log.py`: `original_digest` column, added to existing files when they are opened; `replay` skips decisions whose original or translation changed (FR-036). Tests in `tests/test_log.py`, `tests/test_decisions.py` and `tests/test_web.py`: approve, edit and reject, each followed by a change of the original and of the translation; undo
- [X] T105 [US1] Protected names from `protected-names.txt` in `src/translation_review/config.py` and `src/translation_review/cli.py`; the environment variable for them is removed. Tests in `tests/test_config.py` and `tests/shopify/test_store_commands.py`
- [X] T106 [US1] Sync button (FR-038): `ShopifyStore.sync` in `src/translation_review/shopify/store.py`, `POST /sync` in `src/translation_review/web/app.py`, shown only by `serve`. Tests in `tests/shopify/test_store_read.py`, `tests/shopify/test_store_commands.py` and `tests/test_web.py`
- [X] T089 Run `scripts/check.sh`, push, confirm CI green, open the pull request

**Checkpoint**: the tool reads a real store safely.

---

## Phase 7: Shopify write (PR 6)

**Goal**: US2 against the store, with write outcomes in the log.

**Independent test**: on the development store each action and its undo shows in the admin; a
change made in the admin blocks the decision; an interrupted write shows as unconfirmed.

### Specification change (first)

- [X] T107 [US2] An outdated translation enters the queue whatever its origin (FR-017), and an undo keeps the outdated mark (FR-023): spec.md, data-model.md

### Tests (write first, see them fail)

- [X] T108 [P] [US2] `tests/test_review.py`: outdated `MANUAL` and `UNKNOWN` translations are in the queue with `OUTDATED` and their origin, current ones are not. `tests/shopify/test_store_commands.py`: with `serve --write`, approve, change the original, the item is back; approving again clears it
- [X] T090 [P] [US2] `tests/shopify/test_store_write.py`: approve and edit re-read the product and register `MANUAL` with the fresh digest; reject calls `translationsRemove`; undo registers the previous value and source, or removes when there was none; `userErrors` raise `StoreError`
- [X] T091 [P] [US2] `tests/test_decisions.py` (writing): a `STARTED` entry is committed before the store call; success adds `WRITTEN`, a `StoreError` adds `FAILED` with the error; an exception raised after the store call and before the outcome leaves an unconfirmed `STARTED` entry shown on the next start; undo accepts only `WRITTEN` entries; a `LOCAL` approve or reject in the same log hides no item (FR-037); the change check uses a fresh read of the store
- [X] T092 [P] [US2] `tests/test_web.py`: in writing mode a store error returns 502 naming the error without request data; unconfirmed writes are listed on every page load

### Implementation

- [X] T109 [US2] Queue of FR-017 in `src/translation_review/review.py`, `was_outdated` in `src/translation_review/log.py`
- [X] T093 [US2] Add a `WritableStore` protocol with register and remove to `src/translation_review/stores.py`, separate from `TranslationStore` because the offline demo never writes, and implement it in `src/translation_review/shopify/store.py`
- [X] T094 [US2] Writing mode in `src/translation_review/decisions.py`: `STARTED`, store call, `WRITTEN` or `FAILED`; undo limited to `WRITTEN`; the store catalogue is shown without replaying `LOCAL` entries (FR-037)
- [X] T095 [US2] `serve --write` in `src/translation_review/cli.py` behind the write guard; the page shows the writing mode
- [ ] T096 [US2] On the development store with `serve --write`: approve, edit, reject and undo, check each in the Shopify admin; edit a translation in the admin while the page is open and confirm the decision stops; note the results in the pull request
- [X] T097 Run `scripts/check.sh`, push, confirm CI green, open the pull request

**Checkpoint**: feature complete.

---

## Phase 8: Polish (inside PR 6 unless it grows past a 20-minute review)

- [ ] T098 Walk through every scenario of `specs/001-translation-review/quickstart.md`, except the missing texts, and fix any difference in code or docs
- [X] T099 Scan the working tree and the full git history for secrets and personal data (`gitleaks git`, plus a search for absolute paths, usernames, email addresses and real store domains); resolve every hit
- [ ] T100 Read the README end to end against readme-guide.md, with writing covered in Connecting a store and current evaluation numbers

---

## Phase 9: Clearer page

**Goal**: a page for content editors (FR-015, FR-016, FR-025, FR-027, FR-039, FR-040).

- [X] T110 Constitution 1.1.0, `spec.md`, `plan.md`, `data-model.md`, `quickstart.md` and the contracts

### Tests (write first, see them fail)

- [X] T111 [P] [US1] `tests/test_preview.py`: only the listed elements appear; attributes, scripts, styles, images and link targets never do; text and entities are escaped exactly once; unclosed, stray, malformed and deeply nested tags stay inside the preview; highlights are kept
- [X] T112 [P] [US2] `tests/test_changes.py`: only the changed words, with a few words around them
- [X] T113 [P] [US1] `tests/shopify/test_store_read.py`: product addresses per language, absent for unpublished products and languages and for anything but `https`
- [X] T114 [P] [US1] [US2] `tests/test_web.py`: open and closed items, "Show HTML", order of buttons, "View in store", one-line messages, history, badge, notice

### Implementation

- [X] T115 [US1] `src/translation_review/web/preview.py` and `src/translation_review/web/changes.py`
- [X] T116 [US1] Product addresses in `src/translation_review/shopify/` and `src/translation_review/catalogue.py`
- [X] T117 [US1] [US2] `src/translation_review/web/app.py`, `templates/page.html`, `static/page.css`, `src/translation_review/cli.py`
- [X] T118 README, screenshots for the project owner
- [X] T119 Run `scripts/check.sh`, push, confirm CI green, open the pull request once the owner agrees

---

## Language model check (after PR 6)

A separate feature: its specification, plan and tasks are written after PR 6 is merged.

---

## Phase 10: Missing translations (PR 4a)

**Goal**: US4.

**Independent test**: in the demo, "Missing" lists the Dutch description of the Nordvik Duo Jacket; a
rejected translation joins it and leaves after an undo.

- [X] T120 [US4] `spec.md`, `plan.md`, `data-model.md`, `quickstart.md` and the contracts
- [X] T121 [US4] The project owner reviews the change to the spec

### Tests (write first, see them fail)

- [X] T066 [P] [US4] `tests/test_review.py`: each text and enabled language without a translation, in the order of FR-018; after a reject and its undo; an empty translation is not missing; a language that is not enabled is left out
- [X] T122 [P] [US4] `tests/shopify/test_store_read.py`: the enabled languages come from the store, and one that is enabled but not published still counts
- [X] T067 [P] [US4] `tests/test_web.py`: closed lines with product, field and language that open to the original; "Show HTML"; "View in store"; language filter with its counts, kept between pages and after a sync; no buttons for decisions and no risk filter; the message when nothing is missing; store text is escaped

### Implementation

- [X] T068 [US4] `src/translation_review/review.py`, `src/translation_review/catalogue.py`, `src/translation_review/sample_data/__init__.py` and `src/translation_review/shopify/store.py`
- [X] T069 [US4] `src/translation_review/web/app.py`, `templates/page.html` and `static/page.css`
- [X] T123 [US4] README, and screenshots for the project owner
- [X] T070 Run `scripts/check.sh`, push, confirm CI green, open the pull request once the owner agrees

**Checkpoint**: products without translations are visible, offline and with a store.

---

## Phase 5: Unknown-origin filter (PR 4b)

**Goal**: US5.

**Independent test**: each sample translation appears under exactly one origin.

- [ ] T065 [P] [US5] `tests/test_review.py`: the unknown view holds only `UNKNOWN` translations that are not outdated, risk-sorted; every translation is in exactly one of queue, unknown, or neither (`MANUAL`)
- [ ] T124 [P] [US5] `tests/test_web.py`: `?view=unknown` lists them with their warnings and decisions
- [ ] T125 [US5] The view in `src/translation_review/review.py`, `src/translation_review/web/app.py` and `templates/page.html`
- [ ] T103 [US5] `docs/checks.md`: remove the note that translations of unknown origin are not listed

---

## Dependencies and execution order

- Phases run in the order 1, 2, 3, 4, 6, 7, 8, 9, 10, then the language model features, then 5; each is one
  pull request merged after review before the next starts.
- Phase 2 needs Phase 1 (project and CI). Phase 3 needs Phase 2 (tags tokenizer, warning types,
  sample loader, evaluation). Phase 4 needs Phase 3 (complete checks). Phase 5 needs Phase 4
  (review, web). Phase 6 needs Phase 4 (log, decisions, web) and T082 passing before T083 starts.
  Phase 7 needs Phase 6.
- Inside a phase: tests before implementation; models before services; services before web
  and CLI.

## Parallel opportunities

- Phase 1: T003, T004 alongside T001 and T002.
- Phase 2: all tests T011 to T018 in parallel; then T019, T020, T022, T023, T025 in parallel;
  T021 before T024; T024 and T025 before T026.
- Phase 3: tests T035 to T038 in parallel; T039 to T042 in parallel; then T043.
- Phase 4: tests T047 to T053 in parallel; T054, T055, T058 in parallel; then T056, T057, T059,
  T060, T061.
- Phase 6: tests T071 to T078 in parallel.
- Phase 7: tests T090 to T092 in parallel.

Example, Phase 2:

```text
T011 test_numbers.py | T012 test_units.py | T013 test_quantities.py | T014 test_sizes.py
T015 test_tags.py | T016 test_sample_data.py | T017 test_evaluation.py | T018 test_cli.py
```

## Implementation strategy

- MVP: Phases 1 to 4 give an offline reviewer tool with every check, the queue, decisions, log and
  undo (US1, US2 in dry run, US3, and the evaluation of US6).
- Phases 6 and 7 connect the store, behind the verification stop condition. The language model check
  follows Phase 10, and Phase 5 completes the P2 stories.
- Every phase leaves the project working and publishable.
