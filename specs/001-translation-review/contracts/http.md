# Contract: Review Page (HTTP)

One server-rendered HTML page with several views. No JavaScript is required.

## Transport and security

- Listens on `127.0.0.1` only (FR-028).
- Starlette `TrustedHostMiddleware` with `allowed_hosts=["127.0.0.1", "localhost"]`: any other
  `Host` header gets `400` before reaching a route, which also blocks DNS rebinding.
- Every request that changes data is a `POST` carrying a `csrf_token` form field. The token is
  random per server process (`secrets.token_urlsafe`), rendered into each form, and compared in
  constant time. A wrong or missing token gets `403` and changes nothing. No cookies are used:
  without a session, a token that other origins cannot read is enough (OWASP synchronizer token
  pattern).
- Templates are rendered with autoescape on; store text is never marked safe and store HTML is
  never sent as markup (FR-027). Highlights are built by splitting the text into escaped segments, not
  by inserting markup into it.
- The preview is a tree built from the tokenizer's output. Its nodes are escaped text or one of `p`,
  `h1` to `h6`, `ul`, `ol`, `li`, `table`, `thead`, `tbody`, `tr`, `th`, `td`, `br`, `b`, `strong`, `em`,
  `i`. The template writes each element from this list, without attributes, and always closes it.
  Headings are written as `p` with a class, so that they stay out of the page's own outline. Any other
  tag is left out and its text kept; the content of `script` and `style` is left out; a malformed tag
  appears as text. A link keeps only its text.
- Every response carries `Content-Security-Policy: default-src 'none'; style-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'`, plus
  `X-Content-Type-Options: nosniff` and `Referrer-Policy: no-referrer` (FR-033). The page has no
  scripts and no images, no `style` attributes and no `<style>` elements; its only resource is the
  local stylesheet below.
- Error pages show the error code and message from the store, never request headers or tokens
  (FR-034).

## Routes

### `GET /`

Query parameters, all optional:

| Parameter | Values | Effect |
|-----------|--------|--------|
| `view` | `queue` (default), `unknown`, `missing`, `outdated`, `log` | Which list is shown |
| `language` | `en`, `it`, `nl`, repeatable | The columns shown; all when absent. `en` alone gets `422` |
| `preview` | `1` | Adds the preview below each source text |
| `risk` | `high`, `medium`, `low`, `none`, repeatable | Limits the queue to rows with a translation, in a column shown, that has a warning of one of these severities, or no warnings for `none`; all when absent |
| `notice` | log entry id | Shows what that entry wrote or would have written |
| `changed` | translation key | Shows the "text changed in the store" message for that item |
| `refused` | log entry id | Shows why an undo of that entry was refused |
| `confirm_reject` | translation key | Shows the reject warning (FR-021) and a confirm button |

The page always shows the mode (offline demo, dry run, or writing to the store), the limits
statement (FR-016), every unconfirmed write (a `STARTED` entry without outcome, FR-022) with a
prompt to check it in the store, and, per row, field and one column per language shown. A
translation to review has its origin, warnings with reasons and highlighted spans, or "No warnings
found", and its own forms. Any other translation in the row has only its text and origin, or "No
translation". The original highlights what the warnings of all columns shown point at. The number at
each risk level counts translations to review in the columns shown.

Response: `200 text/html`.

### `POST /decisions`

Form fields: `csrf_token`, `product_id`, `field`, `locale`, `action` (`approve`, `edit`,
`reject`), `value` (for `edit` only), `fingerprint`, and optionally `language`,
`risk` and `preview`, the chosen view, which every redirect keeps.

- Fingerprint differs from the current state (FR-024): `303` to `/?changed=<key>`; nothing is
  logged or written.
- Dry run: a `LOCAL` entry is logged: `303` to `/?notice=<entry id>`.
- Writing: a `STARTED` entry is logged, the store is written, then a `WRITTEN` entry: `303` to
  `/?notice=<entry id>`. A store error logs a `FAILED` entry with the error and returns a `502`
  page naming it.

`reject` is only accepted from the confirm view, which sets `confirmed=1`; without it the response
is `303` to `/?confirm_reject=<key>`.

### `POST /undo`

Form fields: `csrf_token`, `entry_id`, and optionally `language`, `risk` and `preview`, as above.

- The entry is not `LOCAL` (dry run) or `WRITTEN` (writing), or the current state differs from
  its state after (FR-023): `303` to `/?refused=<entry id>`; nothing is logged or written.
- Otherwise the previous text and source are restored and the UNDO is logged as any decision
  (`LOCAL`, or `STARTED` then `WRITTEN` or `FAILED`): `303` to `/?notice=<new entry id>`.

### `GET /page.css`

The single stylesheet, from `web/static/page.css`, as `text/css`. Small and framework-free: one
panel per text, the languages side by side, the log as a table, risk level as a text label with a matching
colour (never colour alone), highlighted differences, a visible focus outline (FR-015).

### Other

Unknown routes: `404`. Wrong method: `405`. Malformed form: `422` (FastAPI default).
