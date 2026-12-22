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
- The formatted text is a tree built from the tokenizer's output. Its nodes are escaped text, a
  highlight, or one of `p`, `ul`, `ol`, `li`, `table`, `tr`, `th`, `td`, `br`, `b`, `strong`, `em`, `i`. The template
  writes each element from this list, without attributes from the store, and always closes it. A
  heading is written as `p` with a class, so that it stays out of the page's own outline. Any other tag
  is left out and its text kept; the content of `script` and `style` is left out; a malformed tag
  appears as text; a link keeps only its text.
- The only link to another site is "View in store". Its address comes from the store, is used only
  when it starts with `https://`, and opens with `rel="noopener noreferrer"`.
- Every response carries `Content-Security-Policy: default-src 'none'; style-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'`, plus
  `X-Content-Type-Options: nosniff` and `Referrer-Policy: no-referrer` (FR-033). The page has no
  scripts and no image files (its one icon is inline SVG), no `style` attributes and no `<style>` elements; its only resource is the
  local stylesheet below.
- Error pages show the error code and message from the store, never request headers or tokens
  (FR-034).

## Routes

### `GET /`

Query parameters, all optional:

| Parameter | Values | Effect |
|-----------|--------|--------|
| `view` | `queue` (default), `missing`, `unknown`, `history` | Which list is shown |
| `language` | `it`, `nl` | Limits the queue and the missing texts to that language; all when absent |
| `risk` | `high`, `medium`, `low`, `none`, repeatable | Limits the queue to items with a warning of one of these severities, or without warnings for `none`; all when absent |
| `notice` | log entry id | Names that decision in one line, with its undo |
| `changed` | translation key | Shows the "text changed in the store" message for that item |
| `refused` | log entry id | Shows why an undo of that entry was refused |
| `synced` | `1` | Says that the store was read |
| `confirm_reject` | translation key | Shows the reject warning (FR-021) and a confirm button |

The page always shows a badge for the mode ("Demo", "Test mode" or "Live") with the store's name, and
every unconfirmed write (a `STARTED` entry without outcome, FR-022) with a prompt to check it in the
store. The queue, called "To review", carries the notice of FR-016 and, per item, original,
translation, language, field, origin, warnings with reasons and highlighted spans, or "No warnings
found". A checkbox on each description, "Show HTML", swaps the formatted text for its source without a
request; it starts checked when a warning is about the HTML (`UNSAFE_MARKUP`, `MALFORMED_MARKUP`,
`BLOCK_STRUCTURE`, `INLINE_STRUCTURE`). The missing texts, called "Missing", are closed lines with product,
field and language that open to the original, with "Show HTML" off (FR-018); `risk` is kept for the
queue and has no effect there. The history lists each decision on one line (FR-039).

Response: `200 text/html`.

### `POST /decisions`

Form fields: `csrf_token`, `product_id`, `field`, `locale`, `action` (`approve`, `edit`,
`reject`), `value` (for `edit` only), `fingerprint`, and optionally `language` and
`risk`, the chosen filters, which every redirect keeps.

- Fingerprint differs from the current state (FR-024): `303` to `/?changed=<key>`; nothing is
  logged or written.
- Dry run: a `LOCAL` entry is logged: `303` to `/?notice=<entry id>`.
- Writing: a `STARTED` entry is logged, the store is written, then a `WRITTEN` entry: `303` to
  `/?notice=<entry id>`. A store error logs a `FAILED` entry with the error and returns a `502`
  page naming it.

`reject` is only accepted from the confirm view, which sets `confirmed=1`; without it the response
is `303` to `/?confirm_reject=<key>`.

### `POST /undo`

Form fields: `csrf_token`, `entry_id`, and optionally `language` and `risk`, as above.

- The entry is not `LOCAL` (dry run) or `WRITTEN` (writing), or the current state differs from
  its state after, or the original changed (FR-023): `303` to `/?refused=<entry id>`; nothing is logged or written.
- Otherwise the previous text and source are restored and the UNDO is logged as any decision
  (`LOCAL`, or `STARTED` then `WRITTEN` or `FAILED`): `303` to `/?notice=<new entry id>`.

### `POST /sync`

Only with a store; `404` in the offline demo. Form fields: `csrf_token`, and optionally `view`,
`language` and `risk`, which the redirect keeps.

Reads the whole store again (FR-038), then `303` to `/?view=<view>&synced=1`. If the store cannot be
read, returns a `502` page naming the error and keeps what was read before.

### `GET /page.css`

The single stylesheet, from `web/static/page.css`, as `text/css`. Pages link to it with a version made
from its content, so that a browser does not use an old copy. Small and framework-free: one
panel per item, original and translation side by side, the history as one line per decision, risk level as a text label with a matching
colour (never colour alone), highlighted differences, a visible focus outline (FR-015).

### Other

Unknown routes: `404`. Wrong method: `405`. Malformed form: `422` (FastAPI default).
