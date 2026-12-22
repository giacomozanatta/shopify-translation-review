# Research: Translation Review

All facts below were read in official documentation on 2026-12-22. Each decision links its
source. Anything the docs do not state is marked **not in docs** and is settled by the store
verification (R1) instead of assumed.

## R1. Translation source and outdated status

**Facts**

- API version 2027-01 is a release candidate (released 2027-01-01, accessible until
  2028-01-16); 2026-10 is the latest stable.
  [Versioning](https://shopify.dev/docs/api/usage/versioning)
- `Translation` has `source: TranslationSource!`, `outdated: Boolean!`, `key`, `locale`, `value`,
  `updatedAt`.
  [Translation](https://shopify.dev/docs/api/admin-graphql/2027-01/objects/Translation)
- `TranslationInput` has an optional `source`; when omitted, `UNKNOWN` is stored. Each write
  replaces the stored source. Writes from versions before 2027-01 are stored as human-made.
  [TranslationInput](https://shopify.dev/docs/api/admin-graphql/2027-01/input-objects/TranslationInput),
  [Changelog](https://shopify.dev/changelog/posts/translations-can-record-their-source)
- `outdated` means "the original content has changed since this translation was updated". How
  it is computed, and whether `source` survives it, is **not in docs**.
- **The docs disagree on the enum values.** The reference page lists `AUTO_TRANSLATED`,
  `MANUAL`, `UNKNOWN`
  ([TranslationSource](https://shopify.dev/docs/api/admin-graphql/2027-01/enums/TranslationSource));
  the changelog of 2026-12-17 lists `AI`, `HUMAN`, `UNKNOWN`.
- **Settled by introspection on the development store** (run by the project owner, 2026-12-22):
  `TranslationSource` has `AUTO_TRANSLATED`, `MANUAL`, `UNKNOWN`. The reference page is right.
  The store's description of `MANUAL` asks to keep it when the original changes until a person
  reviews it, which matches listing outdated human-reviewed translations (FR-018) and never
  replacing them automatically.

**Decision**

- The API version lives in one constant, `SHOPIFY_API_VERSION = "2027-01"`, and the README says
  it is a release candidate.
- The store's enum literals live in one place: `Source`, a `StrEnum` whose values are exactly
  `AUTO_TRANSLATED`, `MANUAL`, `UNKNOWN`. Fixtures, the sample file, the log and the contracts use
  the same literals. `verify-store` compares the enum with the live one by introspection, so a
  change in the release candidate is caught before any write.
- A `MANUAL` translation keeps its source when the original changes; it is listed as outdated.
  Approving or editing it registers `MANUAL` again with the current digest, which clears
  `outdated`.
- `translation-review verify-store --write` runs before any store code is built on:
  1. before any write, reads the `TranslationSource` enum values by introspection and compares
     them with `STORE_SOURCE_VALUES`; on a mismatch it stops without writing;
  then, on a throwaway product:
  2. registers a translation with `AUTO_TRANSLATED` and reads it back as `AUTO_TRANSLATED`;
  3. registers it again with `MANUAL` and reads it back as `MANUAL`;
  4. changes the original and reads the translation back as outdated.
  Any failure stops the work and is reported to the project owner (plan, "Stop conditions").
  The project owner also checks the enum values by hand.

**Alternatives rejected**: trusting either doc page alone (they conflict); inferring origin
from `updatedAt` or a local list (the store has a real field).

## R2. Authentication

**Facts**

- New admin-created custom apps can no longer be created; new apps are made in the Dev
  Dashboard or with Shopify CLI.
  [Admin custom apps](https://shopify.dev/docs/apps/build/authentication-authorization/legacy/admin-custom-apps)
- Client credentials grant: `POST https://{shop}.myshopify.com/admin/oauth/access_token` with
  `client_id`, `client_secret`, `grant_type=client_credentials`; returns `access_token`, `scope`,
  `expires_in` (86399). No refresh token: request again. Only works when the app and the store
  belong to the same organization, so the development store must be created from the Dev
  Dashboard.
  [Client credentials grant](https://shopify.dev/docs/apps/build/authentication-authorization/client-credentials-grant)
- Requests: `POST https://{shop}.myshopify.com/admin/api/{version}/graphql.json` with header
  `X-Shopify-Access-Token`. [Admin GraphQL](https://shopify.dev/docs/api/admin-graphql)

**Decision**: client credentials grant. `SHOPIFY_CLIENT_ID` and `SHOPIFY_CLIENT_SECRET` come
from the environment; the token stays in memory and is requested again when it expires. No OAuth
flow, no stored token.

**Alternative rejected**: a long-lived admin token (no longer available to new apps).

## R3. Access scopes

[Access scopes](https://shopify.dev/docs/api/usage/access-scopes): `write_products` (also grants
read), `write_translations` (also grants read), `read_locales`. The app version installed on the
store must carry them; the grant ignores a `scope` parameter (R2). Locales are never enabled by the
tool, so `write_locales` is not requested.

The token response's `scope` lists "the access scopes that the store granted to your app
installation"; whether implied read scopes are listed is **not in docs**
([Client credentials grant](https://shopify.dev/docs/apps/build/authentication-authorization/access-tokens/client-credentials-grant)).

**Decision** (FR-035): after obtaining a token, the client reads the granted scopes and stops
with an explanation if any scope is outside `write_products`, `write_translations`,
`read_locales` and the read scopes the two write scopes already include (`read_products`,
`read_translations`). `verify-store` prints the granted scopes, so the owner sees what the store
actually returns.

**Observed** on the development store by the project owner (2026-12-22, client credentials
grant, Admin API 2027-01): granted scopes `write_products`, `write_translations`, `read_locales`,
with no implied read scopes listed; `shopLocales` returns `en` (primary), `it`, `nl`, all
published. The accepted set above still allows the two read scopes, as approved, in case a store
lists them.

## R4. Reading and writing translations

**Facts** (all 2027-01)

- `translatableResources(resourceType: PRODUCT, first, after)` returns `resourceId`,
  `translatableContent { key value digest locale }` and `translations(locale:, outdated:)`.
  [translatableResources](https://shopify.dev/docs/api/admin-graphql/2027-01/queries/translatableResources),
  [TranslatableResource](https://shopify.dev/docs/api/admin-graphql/2027-01/objects/TranslatableResource)
- `translatableResource(resourceId:)` reads one product.
  [translatableResource](https://shopify.dev/docs/api/admin-graphql/2027-01/queries/translatableResource)
- Product keys include `title` and `body_html`.
  [TranslatableResourceType](https://shopify.dev/docs/api/admin-graphql/2027-01/enums/TranslatableResourceType)
- `translationsRegister(resourceId:, translations: [TranslationInput!]!)` needs the current
  `translatableContentDigest`; `translationsRemove(resourceId:, translationKeys:, locales:)`
  removes. Both return `userErrors { code field message }` of type `TranslationUserError`.
  [translationsRegister](https://shopify.dev/docs/api/admin-graphql/2027-01/mutations/translationsRegister),
  [translationsRemove](https://shopify.dev/docs/api/admin-graphql/2027-01/mutations/translationsRemove),
  [TranslationErrorCode](https://shopify.dev/docs/api/admin-graphql/2027-01/enums/TranslationErrorCode)
- A specific code for a stale digest is **not in docs**.

**Decision**

- One query per page reads both locales with aliases (`it: translations(locale: "it")`,
  `nl: translations(locale: "nl")`), keeping only `title` and `body_html`.
- Before every write, the product is read again with `translatableResource`; its values,
  sources and digest feed the fingerprint check (FR-024) and the fresh digest is used for the
  write.
- Approve and edit call `translationsRegister` with `MANUAL` and the current digest; reject calls
  `translationsRemove`; undo registers the previous value and source, or removes when there was
  none.
- Any `userErrors` entry aborts the operation; its code and message are logged as the outcome
  `FAILED` and shown to the reviewer. No code is special-cased, since none is documented for
  digests.
- A write can succeed and the program stop before its outcome is logged. A `STARTED` entry is
  therefore committed before every store call, and the page shows any `STARTED` entry without an
  outcome so the reviewer can check the store (data-model.md, Decision log). Undo only trusts
  `WRITTEN` entries.

**Alternative rejected**: logging only after the write (a crash in between leaves a store change
with no trace).

## R5. Rate limits, pagination, errors

**Facts**

- Cost-based leaky bucket; responses carry `extensions.cost.throttleStatus { maximumAvailable,
  currentlyAvailable, restoreRate }`; one query may cost at most 1,000 points; a top-level
  `THROTTLED` error means wait, and the recommended back-off is one second.
  [Rate limits](https://shopify.dev/docs/apps/build/apis/graphql-admin/rate-limits),
  [Limits](https://shopify.dev/docs/api/usage/limits)
- Cursor pagination with `first`/`after` and `pageInfo { hasNextPage endCursor }`, at most 250
  per page. [Pagination](https://shopify.dev/docs/api/usage/pagination-graphql)
- Errors may come with HTTP 200 in a top-level `errors` array (`THROTTLED`, `ACCESS_DENIED`,
  `MAX_COST_EXCEEDED`, …); mutations report validation problems in `userErrors`. Check whether a
  mutation took effect before retrying one that returned top-level errors.
  [Response codes](https://shopify.dev/docs/api/usage/response-codes)

**Decision**

- The client follows `pageInfo` until `hasNextPage` is false; page size 50 keeps each query's
  cost well under the limit.
- On `THROTTLED` it waits for the time `throttleStatus` says is needed to restore the requested
  cost (at least one second) and retries the same query, at most 5 times, then fails loudly.
- Queries only are retried. A mutation that returns top-level errors is not retried; the
  operation fails and the reviewer is told, so a write is never repeated blindly.
- Other top-level errors and non-200 statuses raise `StoreError` with the code and message; the
  page or command shows it.

## R6. Products for sample data

**Facts**

- `productCreate(product: ProductCreateInput)` with `title`, `descriptionHtml`, `vendor`, `tags`;
  `productUpdate(product: ProductUpdateInput)` with `id`; `productDelete(input: { id })`.
  `userErrors { field message }`.
  [productCreate](https://shopify.dev/docs/api/admin-graphql/2027-01/mutations/productCreate),
  [productUpdate](https://shopify.dev/docs/api/admin-graphql/latest/mutations/productUpdate),
  [productDelete](https://shopify.dev/docs/api/admin-graphql/latest/mutations/productDelete)
- `products(query: "tag:…")`; all of a product's tags count as one field, so a tag query can
  match across tags. [Search syntax](https://shopify.dev/docs/api/usage/search-syntax)
- `shopLocales` lists enabled locales; translations are only accepted for them.
  [shopLocales](https://shopify.dev/docs/api/admin-graphql/2027-01/queries/shopLocales)

**Decision**

- `sample load`: check `shopLocales` for `it` and `nl`, else stop with the steps to enable them
  in the admin; find existing demo products by `tag:"translation-review-demo"`, then keep only
  those whose `tags` contain the exact tag; create or update each sample product by handle; read
  digests; register translations with each entry's source; finally apply every `updated_en`, which
  makes those translations outdated.
- Demo products are created with `status: DRAFT`, so the harmless link and `<script>` sample texts
  are never shown on the storefront.
- Whether Shopify strips `<script>` tags or `on…` attributes from `descriptionHtml` is **not in
  docs** ([ProductInput](https://shopify.dev/docs/api/admin-graphql/latest/input-objects/ProductInput)).
  The tool never relies on the store to sanitize. `sample load` reads back each description and
  reports any that differ from the sample file, so a store that alters them is visible rather
  than silently changing the evaluation.
- `sample reset`: same lookup with the exact-tag check; delete only those products.
- The `productDelete` input fields are **not in docs**; the verification run (R1) exercises
  delete on its throwaway product before `sample reset` relies on it.

## R7. Web page and local security

- FastAPI 0.168 on Starlette 1.11. `TrustedHostMiddleware(allowed_hosts=["127.0.0.1",
  "localhost"])` answers 400 to other hosts and ignores the port.
  [Starlette middleware](https://www.starlette.io/middleware/#trustedhostmiddleware)
- `Jinja2Templates(directory=…)` turns autoescape on for `.html`.
  [Starlette templates](https://www.starlette.io/templates/#autoescape)
- FastAPI and Starlette ship no CSRF protection. The synchronizer token pattern applies: an
  unpredictable token in a hidden field, compared on the server, never in a cookie.
  [OWASP CSRF cheat sheet](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html)
- Forms need `python-multipart`; `TestClient` needs `httpx`.
  [Forms](https://fastapi.tiangolo.com/tutorial/request-forms/),
  [Testing](https://fastapi.tiangolo.com/tutorial/testing/)
- Uvicorn is started with `uvicorn.run(app, host="127.0.0.1", port=…)`.
  [Uvicorn settings](https://www.uvicorn.org/settings/)

- `default-src 'none'` blocks inline scripts, event handler attributes, inline styles and every
  external resource; `form-action`, `frame-ancestors` and `base-uri` do not fall back to it and are
  set explicitly.
  [CSP](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy),
  [default-src](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy/default-src),
  [form-action](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy/form-action),
  [frame-ancestors](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy/frame-ancestors),
  [base-uri](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy/base-uri),
  [nosniff](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/X-Content-Type-Options),
  [Referrer-Policy](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Referrer-Policy)
- `<mark>` has a default yellow background in the browser's own stylesheet, so highlights stay
  visible even if the stylesheet fails to load.
  [HTML rendering](https://html.spec.whatwg.org/multipage/rendering.html)
- `style-src 'self'` allows stylesheets from the page's own origin; without `'unsafe-inline'`, a
  nonce or a hash, `style` attributes and `<style>` elements stay blocked.
  [style-src](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy/style-src)
- Headers are added to every response with an `@app.middleware("http")` function.
  [FastAPI middleware](https://fastapi.tiangolo.com/tutorial/middleware/)

**Decision**: one CSRF token per server process (no sessions, no cookies). The policy is
`default-src 'none'; style-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'`, with `X-Content-Type-Options: nosniff` and `Referrer-Policy: no-referrer`; the page has
no scripts and no images, and one local stylesheet, `web/static/page.css`, served by a plain
route as `text/css` (which `nosniff` requires). The stylesheet is small and framework-free: a
clear table, original and translation side by side, risk level as a text label with a matching
colour, highlighted differences, and a visible focus outline. `frame-ancestors 'none'` will need revisiting if the page is ever embedded in
the Shopify admin. Tests use
`TestClient(app, base_url="http://127.0.0.1")` so the host check stays as in production.

## R8. Quantities

**Decision**

- Two functions with one shared type: `extract_quantities(text, locale) -> list[Quantity]` and
  `compare_quantities(original, translation) -> list[Warning]`. Another extractor only has to
  produce `Quantity` values.
- Extraction runs on visible text (the text tokens of `checks/tags.py`, R9, whose offsets point
  back into the raw text for highlighting). One pattern finds numbers (`\d{1,3}(?:[.,]\d{3})+(?:[.,]\d+)?` or
  `\d+(?:[.,]\d+)?`), followed by an optional unit from a fixed table: `kg g lb lbs oz cm m in
  inch inches ft °C °F %`. Numbers inside size labels (R9) are excluded.
- Each number gets a usual reading with its language's format and an other reading with the
  opposite format, when valid and different. A grouping separator must be followed by groups of
  exactly three digits, so "1.5" is not a valid Italian number and has only the other reading.
- `in` after a number is read as inches only in English text, because "in" is a common Italian
  and Dutch word.
- A minus sign counts only before a temperature ("-10 °C" is 14 °F). Before other quantities it is
  a dash or a discount, as in "-20%".
- Visible text has character references decoded ("30&nbsp;&deg;C") and a line break where a tag
  separates blocks, so "5" and "10 cm" in two list items are not read as "510 cm".
- Values are `Decimal`, normalised to gram, millimetre or degree Celsius with exact factors
  (1 lb = 453.59237 g, 1 oz = 28.349523125 g, 1 in = 25.4 mm, 1 ft = 304.8 mm,
  °C = (°F − 32) × 5 / 9).
- Matching follows FR-005: every quantity on one side needs an equivalent on the other, in any
  order. A quantity without a usual-reading equivalent but with one when either side uses its
  other reading gives `AMBIGUOUS_NUMBER`; without either, `QUANTITY_MISMATCH`.
- Consequence of FR-005, accepted: repeated equal values are not counted ("2 pockets, 2 zips"
  against "2 tasche" passes). Recorded as a known limit in the README.

**Alternatives rejected**: float (rounding noise in the tolerance); a unit library such as Pint
(one more dependency for eight units).

## R9. Other checks

- **Sizes**: letter sizes `XXS XS S M L XL XXL 3XL` as whole uppercase words not preceded by a
  number, and labelled sizes `(US|UK|EU|IT) ?\d{1,2}(?:[.,]5)?`. Compared as sets (FR-009).
- **Protected names**: case-sensitive whole-word search for each listed name (FR-010).
- **HTML structure** (FR-011), in two modules:
  - `checks/tags.py`, a small tokenizer on `re`: start tags with attributes, end tags, comments
    and text, each with its offsets. Anything starting with `<` followed by a letter or `/` that
    does not form a complete tag (for example a missing `>`), or an attribute with an unclosed
    quote, becomes a `Malformed` token. A `<` followed by anything else is plain text, as in
    "size < 40", except that a comment left open is one `Malformed` token up to the end of the
    text: browsers hide that text too, and looking for the end of each comment again made
    hostile text slow to read. Void tags (`br`, `img`, `hr`, …) never expect an end tag. Attribute values are
    decoded with `html.unescape`. It never repairs or guesses. It is tested on its own and kept
    to about 150 lines; if it grows past that, work stops and the project owner is told.
  - `checks/structure.py` compares the two token streams by category, ignoring text:
    - script elements, `on…` attributes and `a` elements are counted, and `href` values compared
      as a multiset (UNSAFE_MARKUP);
    - malformed tokens, stray end tags, tags closed in the wrong order, and required end tags
      missing at the end are reported (MALFORMED_MARKUP); `p` and `li` end tags are optional;
      void elements (`br`, `img`, `hr`, …) have none;
    - block elements and `br`/inline elements are compared as multisets by name
      (BLOCK_STRUCTURE, INLINE_STRUCTURE), so a moved `<b>` is not reported;
    - to say where, `difflib.SequenceMatcher` aligns the two sequences of structural tags; each
      inserted or deleted tag is described by its position relative to the block elements around
      it, in words ("after the first paragraph", "in the second list item").
  - Broken markup is compared too: a problem the original already has is not reported. When a tag is
    malformed, only that is reported, because the unbalanced tags around it are the same mistake.
  - `SequenceMatcher` takes cubic time on repetitive markup, so it runs only on changes of up to 100
    tags. Longer changes are still all reported, with less exact places.
  - What is written inside `script` and `style` elements is not read as tags.
  - Tags not named in FR-011 are ignored.
  - Placeholders `\{\{[^{}]*\}\}` and `\{[^{}]*\}` must match as a multiset
    (PLACEHOLDER_CHANGED), in `checks/placeholders.py`.
  - Alternatives rejected: `html.parser.HTMLParser`, which passes unparseable markup on as text
    without saying so, so malformed tags would be missed; `html5lib` or `lxml`, which repair markup
    by design and add a dependency.
- **Length**: on visible text, after collapsing whitespace (FR-012).
- **Empty**: when the translation is empty, no other check runs; their warnings would only repeat
  it.

## R10. Tooling and dependencies

| Dependency | Why | Version |
|------------|-----|---------|
| fastapi | Web framework chosen by the project owner | 0.168 |
| uvicorn | Runs the app on 127.0.0.1 | 0.58 |
| jinja2 | Server-rendered page with autoescape | 3.x |
| python-multipart | Required by FastAPI for form posts | latest |
| httpx | Shopify HTTP client; also required by `TestClient` | latest |
| pytest, pytest-cov | Tests and coverage (dev) | latest |
| ruff, mypy | Lint, format, strict types (dev) | latest |

Standard library for the rest: `argparse`, `decimal`, `sqlite3`, `html`, `difflib`, `secrets`,
`hashlib`, `json`, `re`. `uv` manages the environment and the lockfile
([uv projects](https://docs.astral.sh/uv/concepts/projects/sync/)); the quick start is
`uv run translation-review demo`.

## R11. CI

- GitHub Actions on `push` and `pull_request`, `permissions: contents: read` at workflow level,
  every action pinned to a full commit SHA
  ([Secure use](https://docs.github.com/en/actions/reference/security/secure-use)):
  - `actions/checkout` v7.0.1 `3d3c42e5aac5ba805825da76410c181273ba90b1`, `fetch-depth: 0`,
    `persist-credentials: false`
  - `astral-sh/setup-uv` v10.4.2 `36300bab3f61b84e19f32b6bd26b7897f3c7e951`
    ([uv in GitHub Actions](https://docs.astral.sh/uv/guides/integration/github/))
- Steps mirror `scripts/check.sh`: `uv sync --locked`, ruff check, ruff format --check,
  mypy --strict, pytest with coverage, evaluation against the baseline, pip-audit, gitleaks on
  the full history.
- Secret scan: the [gitleaks](https://github.com/gitleaks/gitleaks) release binary runs
  `gitleaks git`, the same command and version in CI and locally. `scripts/gitleaks.env` is the
  only place that sets the version and the SHA-256 of the Linux x64 archive.
  `scripts/install-gitleaks.sh` verifies the archive before unpacking it and fails if it differs;
  `scripts/check.sh` refuses any other installed version. `fetch-depth: 0` is required, otherwise
  the scan sees only the last commit.
- Alternative rejected: `gitleaks/gitleaks-action` v3.0.0. It scans only the commits of the push
  or pull request and skips merge commits, whatever the checkout depth, and on pull requests it
  needs `pull-requests: read` (seen as a 403 with `contents: read` only).
  [Source](https://github.com/gitleaks/gitleaks-action/blob/e0c47f4f8be36e29cdc102c57e68cb5cbf0e8d1e/src/gitleaks.js)
- No secrets and no store are used in CI.

## R12. Locked dependencies and audit

**Facts**

- `uv.lock` records resolved versions; hashes are "retained in the lockfile and exported hashes"
  ([Resolution](https://docs.astral.sh/uv/concepts/resolution/)). `uv sync --locked` fails if
  the lockfile is missing or out of date ([CLI](https://docs.astral.sh/uv/reference/cli/)). That
  `uv sync` verifies the recorded hashes when installing is **not in docs**.
- `uv export --format requirements.txt` emits `--hash` lines unless `--no-hashes` is given;
  `--no-emit-project` leaves the project itself out.
  [Export](https://docs.astral.sh/uv/concepts/projects/export/)
- `pip-audit -r FILE --require-hashes --disable-pip` audits a hashed requirements file without
  installing anything. [pip-audit](https://github.com/pypa/pip-audit) (latest v2.10.1)
- `uvx` runs a pinned tool without adding it to the project.
  [uv tools](https://docs.astral.sh/uv/guides/tools/)

**Decision**

- `uv.lock` is committed and every install uses `uv sync --locked`.
- Because hash verification by `uv sync` is not documented, PR 1 checks it by hand: alter one hash
  in a scratch copy of `uv.lock` and confirm `uv sync --locked` refuses to install. If it does not
  refuse, work stops and a change is proposed (installing from the exported hashed requirements
  with `--require-hashes`).
- Audit, the same locally and in CI: `uv export --locked --format requirements.txt
  --no-emit-project` into a temporary file, then `uvx pip-audit@2.10.1 -r <file>
  --require-hashes --disable-pip`. pip-audit is a pinned tool, not a project dependency.
- Alternative rejected: `pypa/gh-action-pip-audit` (last release 2024-08-08), because the local
  command would then differ from CI.

## R13. Secrets in errors and logs

**Decision** (FR-034): `StoreError` is built only from the response's error codes, fields and
messages and the operation name, never from the request object, its headers or the token. The
client never logs headers. A test sends requests with a recognisable fake token and secret
through every failure path (HTTP error, top-level `errors`, `userErrors`, throttling exhausted,
token request refused) and asserts the fake values appear in no exception text, page and
captured log record.
