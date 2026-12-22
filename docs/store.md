# Connecting a store

[Back to the README](../README.md)

The review page can show the translations of a Shopify store in place of the sample data. It keeps
every decision on this computer, and writes it to the store only when started with `--write`.

## Setup

It requires Shopify Admin API 2027-01 or later. This version adds the `source` field, which records
whether a translation was automatic or reviewed by a person. Earlier versions store every write as
`MANUAL`, so automatic translations could not be told apart. Version 2027-01 is a release candidate
at the time of writing. It is set in
[client.py](../src/translation_review/shopify/client.py).

1. In the Shopify Dev Dashboard, create a development store, and an app with the scopes
   `write_products`, `write_translations` and `read_locales`. Release the app and install it on the
   store. The error `app_not_installed` means that the app was created but not installed. The tool
   stops if the app has any scope beyond these.
2. In the store's settings, enable Italian and Dutch. The main language must be English.
3. Copy `.env.example` to `.env` and fill it in. Git ignores this file.
4. List the brand and product names that must stay unchanged in
   [protected-names.txt](../protected-names.txt), one per line. It starts with the names of the sample
   products. Empty lines and lines starting with `#` are ignored. Without this file, `serve` works
   but does not check names.

```sh
uv run --env-file .env translation-review verify-store --write
uv run --env-file .env translation-review sample load --write
uv run --env-file .env translation-review serve
```

## Reading and sync

`verify-store` checks on a temporary product that the store keeps the source of a translation and
marks it as outdated when the original changes. `sample load` creates the sample products as drafts,
and `sample reset --write` deletes them. `serve` changes the store only with `--write`. When a page
is loaded, it reads the store again if the last read is more than five minutes old. The button "Sync"
reads it at once. A product is also read again before each decision on it.

The eye icon next to a product name opens its page in the store, in the language of the translation.
It is there only for products and languages that are published. If the store is behind a password
page, the browser asks for the password first.

A decision counts only for the original and the translation it was made on. If either changes in the
store, the translation returns to the list with its current text and warnings, and the decision
stays in the history. An outdated translation is always listed, whoever made it. One that the store marks
as `MANUAL` and up to date is not, because a person has reviewed it.

## Writing

Writing decisions to the store takes one more option:

```sh
uv run --env-file .env translation-review serve --write
```

Approve and edit save the translation in the store as `MANUAL`, and reject removes it. Undo writes
the previous text and source back, if nothing has changed since. Decisions made without `--write`
are not sent to the store and hide nothing in this mode. The log records each write before and after
it is made. If the tool stops in between, the page shows the write as unconfirmed, to be checked in
the store.

Commands that change the store need `--write`, and `TRANSLATION_REVIEW_ALLOWED_STORE` must name the
same store as `SHOPIFY_STORE`. Without `--write`, `sample load` and `sample reset` only show what
they would do, and `serve` keeps each decision on this computer.
