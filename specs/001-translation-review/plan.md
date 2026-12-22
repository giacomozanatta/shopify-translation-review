# Implementation Plan: Translation Review

**Branch**: `001-translation-review` | **Date**: 2026-12-22 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/001-translation-review/spec.md`

## Summary

A local tool that runs deterministic, explainable checks on every AI-made product translation
(title and description, English to Italian and Dutch) and shows them riskiest first on one
server-rendered page bound to 127.0.0.1. The reviewer approves, edits or rejects; every decision
goes to an append-only SQLite log and can be undone. Dry run is the default; writes need
`--write` and the allowed store. The same sample file drives the offline demo, the evaluation
in CI, and the development store. Translation origin comes from the store's own `source` field
in Admin API 2027-01, verified on the development store before any code depends on it.

## Technical Context

**Language/Version**: Python 3.12

**Primary Dependencies**: FastAPI, Uvicorn, Jinja2, python-multipart, httpx (research.md, R10)

**Storage**: SQLite (stdlib `sqlite3`) for the decision log, one file per store under `var/`;
JSON sample file shipped with the package

**Testing**: pytest with pytest-cov; ruff; mypy --strict

**Target Platform**: The reviewer's own computer (Linux, macOS), browser on 127.0.0.1

**Project Type**: Single Python package with a CLI and a local web page

**Performance Goals**: The queue for the sample data and for a store of a few hundred products
renders in under a second; the riskiest item is decidable in under 30 seconds (SC-001)

**Constraints**: Offline-capable; no network, store or key in tests or CI; dry run by default;
loopback only; Admin API 2027-01 is a release candidate

**Scale/Scope**: One reviewer, one store, two translation languages, two fields per product

## Constitution Check

*Pre-research and post-design: both pass.*

| Principle | How the plan complies |
|-----------|----------------------|
| I. Publishing safety | `.gitignore` already committed; `.env.example` with fake values only; `example-store.myshopify.com` everywhere; fictional sample brands; the same pinned gitleaks on full history in CI and in `scripts/check.sh` |
| II. Store safety | Dry run default; `--write` plus `SHOPIFY_STORE == TRANSLATION_REVIEW_ALLOWED_STORE` checked in one guard used by every write path; store HTML never sent as markup, and formatted only with elements the app creates; strict CSP; decisions only from a POST with CSRF token; bind 127.0.0.1 plus Host check; only three scopes, checked at runtime; no secrets in errors or logs |
| III. Reviewable code | Small modules per check (structure below); no spec or task references in code; errors raised as `StoreError`/`SampleDataError` and shown, never swallowed |
| IV. Test-first | Each pull request starts with failing tests written from its acceptance scenarios; store tests use recorded responses; the evaluation guards against tests that pass with broken checks |
| V. Simplicity | Five runtime dependencies, each justified; one store interface only because two implementations exist (sample, Shopify); no plugin system for extractors, just a shared `Quantity` type |
| Dependencies and external APIs | Every API fact linked in research.md; open doc conflicts settled by `verify-store`, not assumed; `uv.lock` committed; pip-audit run as a pinned tool, not a dependency |
| Workflow | Seven pull requests below, each working and publishable on its own |

No violations; Complexity Tracking is empty.

## Project Structure

### Documentation (this feature)

```text
specs/001-translation-review/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── readme-guide.md       rules for every README change
├── contracts/
│   ├── cli.md
│   ├── http.md
│   ├── sample-data.md
│   └── shopify.md
├── checklists/requirements.md
└── tasks.md            (created by /speckit-tasks)
```

### Source Code (repository root)

```text
pyproject.toml              project, dependencies, ruff, mypy, pytest settings
uv.lock
.env.example
LICENSE                     MIT
README.md
scripts/check.sh            the local quality gate (contracts/cli.md)
scripts/gitleaks.env        gitleaks version and checksum, the only place they are set
scripts/install-gitleaks.sh download, verify and install that version (Linux x64)
.github/workflows/ci.yml
evaluation/baseline.json
protected-names.txt         names to keep in a store's translations, one per line

src/translation_review/
├── __init__.py
├── cli.py                  argparse entry point, one function per command
├── config.py               environment variables, protected names, write guard
├── catalogue.py            Source, Field, Locale, ProductText, Translation, Catalogue
├── sample_data/
│   ├── __init__.py         load and validate products.json into a Catalogue
│   └── products.json
├── checks/
│   ├── __init__.py         check_translation(): runs every check, returns warnings
│   ├── warnings.py         Severity, WarningKind, Span, Warning
│   ├── tags.py             tokenizer: tags, text and malformed markup, with offsets
│   ├── numbers.py          usual and other readings per locale
│   ├── quantities.py       extract_quantities, compare_quantities
│   ├── units.py            unit table and normalisation
│   ├── sizes.py
│   ├── names.py
│   ├── structure.py        HTML structure comparison
│   ├── places.py           where a tag is, in plain words
│   ├── placeholders.py
│   └── basic.py            empty, identical, length, outdated
├── evaluation.py           evaluate(), baseline comparison, report text
├── review.py               ReviewItem, risk order, views, fingerprint
├── log.py                  SQLite append-only log, effective state replay
├── decisions.py            approve, edit, reject, undo with the change check
├── stores.py               TranslationStore protocol, SampleStore
├── shopify/
│   ├── __init__.py
│   ├── client.py           auth, transport, throttling, errors, pagination
│   ├── operations.py       GraphQL documents and response parsing
│   ├── store.py            ShopifyStore implementing TranslationStore
│   ├── sample_loader.py    sample load and reset
│   └── verify.py           verify-store checks
└── web/
    ├── __init__.py
    ├── app.py              create_app(): routes, host check, CSRF
    ├── templates/page.html
    └── static/page.css     the only stylesheet: table, side by side, risk labels, focus

tests/
├── checks/                 one test module per check module
├── shopify/                recorded responses under tests/shopify/responses/
├── test_evaluation.py
├── test_review.py
├── test_log.py
├── test_decisions.py
├── test_sample_data.py
├── test_config.py
├── test_cli.py
└── test_web.py
```

**Structure Decision**: one package with the checks, the Shopify client and the web page in
separate subpackages, as asked, so the page can later be served inside the Shopify admin without
touching the checks. The web layer depends on `review` and `decisions`, never on `shopify`
directly; the CLI wires the store in.

## Delivery: seven pull requests

Order: 1, 2a, 2b, 3, 5, 6, the clearer page, 4a, the language model features, then 4b. The numbers are names, kept so that
earlier references stay valid. PR 5 and PR 6 use nothing from PR 4 except the log view, where past
decisions are undone; PR 3 needs it too, for undo after a restart, so it is part of PR 3. Until PR 4b,
translations of unknown origin are read but not listed, and the README says so once a store can be
connected.

Each one starts from tests written from the listed acceptance criteria, ends green on
`scripts/check.sh` and CI, updates the README, and leaves the project working and publishable.
[readme-guide.md](readme-guide.md) sets the README's sections, order, wording and style; the README
lines below only name the sections a pull request adds or changes.

### PR 1: Project setup and CI

- `pyproject.toml`, `uv.lock`, `.env.example`, `LICENSE` (MIT), `scripts/check.sh`, CI workflow
  (research.md, R11), pip-audit step (R12), `translation-review --help`.
- Check by hand that `uv sync --locked` refuses an altered hash (R12); stop if it does not.
- Evaluation step runs from PR 2a; in PR 1 the CI has lint, types, tests, gitleaks.
- gitleaks runs as a pinned binary, checksum verified before use; version and checksum live only
  in `scripts/gitleaks.env` (R11). Prove on a local throwaway branch that a secret removed in a
  later commit is still found.
- README: first version, written before the guide.
- Done when: CI is green on the branch and `scripts/check.sh` passes locally.

### PR 2a: Quantities, numbers and sizes, with evaluation

- `catalogue.py`, `checks/warnings.py`, `checks/tags.py`, `checks/numbers.py`,
  `checks/units.py`, `checks/quantities.py`, `checks/sizes.py`, `checks/__init__.py`.
- `sample_data/` with the products and labels for these checks: wrong and correct conversions,
  the reordered translation, the ambiguous number, the changed size, plus the material swap and
  the wrong meaning.
- `evaluation.py`, `translation-review evaluate`, `evaluation/baseline.json`, CI evaluation step.
- Covers FR-005 to FR-009, FR-032; SC-003, SC-004.
- README: the whole file brought in line with the guide; Evaluation, Checks and Quick start added,
  the last with the `evaluate` command. No demo placeholder until the video exists.
- Done when: every labelled error is reported as caught or missed, the material swap and the
  wrong meaning as missed, no false alarm on correct conversions or reordering.

### PR 2b: All other checks

- `checks/names.py`, `checks/structure.py`, `checks/placeholders.py`, `checks/basic.py`
  (empty, identical, length, outdated), wired into `check_translation`.
- Sample data completed to the full FR-029 content (10 products; missing, outdated, `UNKNOWN`
  and `MANUAL` entries; one structure change per level; a moved `<b>`; a harmless added link and
  `<script>`) with labels for these checks; baseline raised.
- Covers FR-003, FR-004, FR-010 to FR-013, FR-029; story 1 scenarios 6 and 7.
- README: Evaluation, Checks and Known limits updated.
- After this pull request the rule-based checks are frozen: no new words, units or special cases.
  A new failure goes into the sample data, as a missed error or a false alarm, and into IDEAS.md.
  Units written as words, such as "32 pollici", stay a known limit.
- Done when: the same evaluation criteria hold on the full sample file, and the moved `<b>` and
  the omitted `</p>` produce no warning.

### PR 3: Offline demo: queue, decisions, log, undo

- `review.py` (queue and log views), `log.py` (all four statuses and the unconfirmed-write query,
  so the schema is final), `decisions.py` (dry run), `stores.py` (SampleStore), `web/`,
  `config.py` (write guard), `translation-review demo`; security headers and CSP (FR-033).
- Covers user stories 1, 2 (dry run), 3; FR-014 to FR-017, FR-019 to FR-028, FR-030, FR-033;
  SC-001, SC-002, SC-005 to SC-007.
- README: Quick start changed to the demo; Security added, saying what is protected (loopback only,
  Host check, CSRF, escaped text, CSP, dry run, allowed store) and what is not (no login, anyone
  using this computer can use the page, local use only).
- Done when: from a fresh clone, `uv run translation-review demo` opens the queue; approve, edit,
  reject (with warning) and undo work and survive a restart.

### PR 5: Shopify read and sample data loading

- First task: `shopify/client.py` and `shopify/verify.py`, then `verify-store --write` on the
  development store. It introspects the `TranslationSource` enum before any write. The project
  owner also checks the values by hand. **Stop condition** below.
- Then `ShopifyStore` read side, `serve` (dry run only), `sample load` (draft products, read-back
  of descriptions), `sample reset`.
- Local decisions count only for the original and translation the reviewer saw (FR-036); protected
  names come from `protected-names.txt` (FR-010).
- Granted-scope check (FR-035, R3) and the secrets test: no token, secret or header in any error,
  page or log (FR-034, R13).
- Covers FR-002, FR-031, FR-034, FR-035; story 1 against a store; SC-008.
- README: Connecting a store added, reading only; Status updated.
- Done when: `verify-store` passes on the development store, `sample load --write` then
  `serve` shows the same queue as the demo, and `sample reset --write` removes only tagged
  products.

### PR 6: Shopify write

- `ShopifyStore` write side, `serve --write`; approve, edit, reject, undo through the store; the
  change check against a fresh read (FR-024); `STARTED` before each store call and `WRITTEN` or
  `FAILED` after; unconfirmed writes shown on the page; undo limited to `WRITTEN` entries; local
  decisions are not replayed (FR-037).
- Outdated translations of every origin enter the queue (FR-017), so an approved translation comes
  back when its original changes.
- README: writing added to Connecting a store.
- Covers story 2 scenarios 5, 6 and 9 against the store; FR-022, FR-023, FR-025, FR-026 for the
  store.
- Done when: on the development store, each action and its undo is visible in the Shopify admin,
  a change made in the admin while the page is open blocks the decision, and a write interrupted
  after the store call (simulated in tests) shows as unconfirmed on the next start.

### Clearer page

- For content editors: formatted texts with the source on demand, closed lines for items without
  warnings, one-line messages, a history with one line per decision, a mode badge and "View in store".
  `web/preview.py` (tree from the tokenizer), `web/changes.py` (what an edit changed), template and
  stylesheet. No new dependency: the tokenizer already splits markup, and nothing from the store is
  passed through, so no HTML sanitizer is needed.
- Starts with the change to the constitution (1.1.0) and to FR-015, FR-016, FR-025 and FR-027.
- The checks and the evaluation do not change.

### Language model check

- A separate feature with its own specification and plan, written after PR 6. It covers what the
  frozen checks cannot understand; its specification is in [002-ai-check](../002-ai-check/spec.md).

### PR 4a: Missing translations

- The page "Missing"; FR-018; user story 4. `review.py` (missing texts), `catalogue.py` (languages),
  `shopify/store.py` (enabled languages), `web/app.py`, template and stylesheet. No new setting,
  dependency or API scope: the enabled languages come with a query that `serve` already makes.
- There is no list of outdated translations, as first planned, because the queue holds them all.
- Before the language model features, because translating missing texts starts from this page.
- Done when: the demo lists the one missing text of the sample data, a reject adds to the list and its
  undo removes it, and a store product without translations is listed once per text and language.

### PR 4b: Unknown-origin filter

- `unknown` view; FR-017; user story 5.
- Done when: each sample translation appears under exactly one origin.

## Stop conditions

Work stops and the project owner is told, with the output, if:

- `verify-store` fails any of its checks: the enum values differ from `STORE_SOURCE_VALUES`, a
  source does not read back, or changing the original does not mark the translation outdated.
- Any API behaviour the plan relies on contradicts the linked documentation.
- A spec requirement turns out to be wrong or impossible.

## Risks

- **Source enum literals**: the docs disagreed; introspection on the development store settled
  them as `AUTO_TRANSLATED`, `MANUAL`, `UNKNOWN` (research.md, R1). The release candidate may
  still change them, so `verify-store` compares the single mapping with the live enum before any
  write.
- **Hash verification**: that `uv sync` checks `uv.lock` hashes is not documented; PR 1 tests it
  by hand before relying on it (research.md, R12).
- **Store sanitizing**: whether Shopify alters descriptions with `<script>` or links is not
  documented; `sample load` reports any description that reads back differently, and products
  are drafts so nothing reaches the storefront.
- **Write then crash**: a store write may succeed with no outcome logged. `STARTED` entries make
  this visible instead of silent (data-model.md, Decision log).
- **Release candidate**: 2027-01 may change before 2027-01-01. The version is one constant and the
  README says so.
- **Dev store organization**: the client credentials grant needs a dev store created from the Dev
  Dashboard (research.md, R2); the README says so before the first command.

## Complexity Tracking

No constitution violations to justify.
